// SPDX-License-Identifier: MIT
// The Bridges page (views/bridges.js), no npm dependencies.
//
//   node --test scripts/tests/bridge_cockpit_rounds.test.mjs
//
// Who can be asked, one question to several, and what came back (skills/a2a/references/rounds.md). Nothing goes out
// without the dialog, text of the other side is text, and a state says only what is known. Invented names.
import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import { pathToFileURL } from 'node:url'
import { cockpitState, loadCockpit, mount, recorder, redraw, settle, waitFor, WEB } from './cockpit_render.mjs'

const { html, views, text, logic, mock } = await loadCockpit()
const api = await import(pathToFileURL(path.join(WEB, 'api.js')).href)
const { BridgesPage } = views.bridges
const { ConfirmDialog } = views.overlays
const nav = views.nav
const en = text.TABLES.en
const b = en.bridges

const NOW = Date.parse('2026-12-01T12:00:00.000Z')
const iso = min => new Date(NOW - min * 60000).toISOString()
const RID = 'r-0123456789abcdef'
const RID2 = 'r-fedcba9876543210'

const entry = over => ({ key: 'direct/peer-a', id: 'peer-a', group: 'others', name: 'Peer A', owner: 'Someone', summary: 'Knows the archive',
  environment: 'prod', can_ask: true, routes: [{ key: 'direct/peer-a', via: null, kind: 'peer', environment: 'prod' }],
  state: { kind: 'card', at: iso(3), checked_at: iso(3), error: null }, ...over })
const viaTeam = (id, over = {}) => entry({ key: `team/${id}`, id, name: id, routes: [{ key: `team/${id}`, via: 'team', kind: 'broker', environment: 'prod' }], ...over })
const ENTRIES = [entry(), viaTeam('peer-b'),
  viaTeam('peer-t', { environment: 'test', routes: [{ key: 'team/peer-t', via: 'team', kind: 'broker', environment: 'test' }] }),
  entry({ key: 'instance/archive', id: 'archive', group: 'own', name: 'Archive', can_ask: false, routes: [], environment: null,
    state: { kind: 'no_address', at: null, checked_at: null, error: null } })]
const directory = (entries = ENTRIES, over = {}) => ({ v: 1, at: iso(0), warnings: [], entries, sources: [{ name: 'direct', ok: true, at: iso(0), error: null }], ...over })
const part = over => ({ key: 'direct/peer-a', name: 'Peer A', via: null, environment: 'prod', status: 'answered', state: 'completed', task_id: 'k', context_id: 'c',
  sent_at: iso(20), in_progress_at: iso(19), ended_at: iso(5), read_at: null, answer: null, note: null, error: null, polls: 1, polled_at: iso(5), next_poll_at: null, ...over })
const answer = value => ({ text: value, truncated: false, untrusted: true })
const round = (parts = [part({ answer: answer('Version 3') })], over = {}) => ({ v: 1, id: RID, created_at: iso(21), closed_at: null, context_id: 'c',
  text: 'Which version do you run?', recipients: parts, ...over })
const data = over => ({ rounds: [], unread: 0, next_due_at: null, unreadable: [], more: 0, directory: directory(), error: null, sending: [], refused: [],
  polling: false, asking: false, rev: 1, ...over })
const DRAFT = { text: '', to: [], id: null, sent: false, why: null }
const state = (over = {}, ui = {}, draft = {}) => cockpitState(NOW, {
  boot: { status: 'ok', error: null, version: '0', config: { bridges: true }, scratch: null }, rounds: { on: true, unread: 0, rev: 1 },
  bridges: { status: 'ok', data: data(over), error: null }, roundDraft: { ...DRAFT, ...draft }, ui: { page: '@bridges', ...ui } })
const page = (s, c = recorder()) => { const el = mount(html`<${BridgesPage} s=${s} c=${c} />`); return { el, c, words: () => el.textContent.replace(/\s+/g, ' ') } }
const button = (el, label) => el.$$('button').find(x => x.textContent.includes(label) || x.getAttribute('aria-label') === label)
const click = el => { assert.ok(el, 'no such button'); return el.click() }
const off = el => el.hasAttribute('disabled')
const called = (c, name) => c.calls.filter(x => x[0] === name).map(x => x.slice(1))

// ------------------------------------------------------------ the tab

test('the tab stands where the server says somebody is there, with the unread count of the shared state', () => {
  const s = state()
  assert.ok(nav.morePages(s).has('@bridges'))
  assert.ok(!nav.pageOrder({ ...s, boot: { ...s.boot, config: {} } }).includes('@bridges'))
  assert.equal(nav.bridgesTabCount({ ...s, rounds: { unread: 4 } }), 4)
  assert.equal(views.home.pageTitleOf(s, '@bridges'), b.tab)
})

test('the texts exist in both languages with the same keys, no dash as punctuation', () => {
  const keys = (o, p = '') => Object.entries(o).flatMap(([k, v]) => (v && typeof v === 'object' ? keys(v, `${p}${k}.`) : [`${p}${k}`])).sort()
  assert.deepEqual(keys(en.bridges), keys(text.TABLES.de.bridges))
})

// ------------------------------------------------------------ who is there

test('the directory: groups, a state that says what was seen, never online', () => {
  const { el, words } = page(state({ directory: directory([...ENTRIES, entry({ ...direct('mine'), group: 'own' }),
    entry({ key: 'direct/peer-u', id: 'peer-u', name: 'Peer U', routes: [{ key: 'direct/peer-u', via: null, kind: 'peer', environment: null }], environment: null,
      state: { kind: 'unreachable', at: iso(65), checked_at: iso(1), error: 'connection refused' } })]) }))
  assert.match(words(), new RegExp(b.group.own))
  assert.match(words(), new RegExp(b.group.others))
  assert.ok(words().includes(b.seen.card('3 min')))
  assert.ok(words().includes(b.seen.broker('team', '3 min')), 'for a broker peer the card proves only the broker')
  assert.ok(words().includes(`${b.seen.failed(null, '1 min')} · ${b.seen.last('1 h')}`), 'when it was checked, and beside it when it was last read')
  assert.doesNotMatch(words(), /online/i)
  assert.ok(!el.$('input[value="instance/archive"]'), 'no address, no box to tick')
})

test('test systems are hidden, counted, never chosen by the page, and shown on a click', () => {
  const { el, words, c } = page(state())
  assert.ok(!words().includes('peer-t'))
  click(button(el, b.showTest(1)))
  assert.deepEqual(called(c, 'roundDraft'), [], 'showing chooses nothing')
  const shown = page(state({}, { roundTests: true }))
  assert.ok(shown.words().includes('peer-t'))
  assert.equal(shown.el.$$('input').filter(x => x.hasAttribute('checked')).length, 0)
  // chosen and hidden again: what goes out never stands out of sight
  assert.ok(page(state({}, {}, { to: ['team/peer-t'] })).words().includes('peer-t'))
})

test('the agent sessions of this machine: name and state, nothing to choose', () => {
  const { el, words } = page(state())
  const box = el.$('.brg-here')
  assert.ok(box && box.textContent.includes('demo-bridge-fc') && words().includes(b.hereNote))
  assert.equal(box.$$('input').length + box.$$('button').length, 0)
})

// ------------------------------------------------------------ who answers, at a glance

const failed = (over = {}) => ({ state: { kind: 'unreachable', at: null, checked_at: iso(2), error: 'timeout', ...over } })
const rows = el => el.$$('.brg-row').map(x => x.$('strong')?.textContent).filter(Boolean)
const row = (el, name) => el.$$('.brg-row').find(x => x.$('strong')?.textContent === name)
const seenIn = (el, name) => row(el, name).$('.brg-seen').textContent.replace(/\s+/g, ' ').trim()
const direct = (id, over = {}) => entry({ key: `direct/${id}`, id, name: id, routes: [{ key: `direct/${id}`, via: null, kind: 'peer', environment: null }], ...over })
/** One Bridge with two ways: straight to it, not reached, and through the broker, which answered */
const twoWays = (over = {}) => entry({ route: 'team/a', state: { kind: 'card', at: iso(1), checked_at: iso(1), error: null },
  routes: [{ key: 'direct/peer-a', via: null, kind: 'peer', environment: 'prod', ...failed({ at: iso(180) }) },
    { key: 'team/a', via: 'team', kind: 'broker', environment: 'prod', state: { kind: 'card', at: iso(1), checked_at: iso(1), error: null } }], ...over })

test('a failure says when it was looked at, also when nothing was ever read', () => {
  const { el } = page(state({ directory: directory([entry(), direct('down', failed()), viaTeam('off', failed({ at: iso(90) }))]) }))
  assert.equal(seenIn(el, 'down'), b.seen.failed(null, '2 min'))
  assert.equal(seenIn(el, 'off'), `${b.seen.failed('team', '2 min')} · ${b.seen.brokerLast('team', '1 h')}`)
  assert.match(b.seen.failed(null, '2 min'), /checked 2 min ago/)
})

test('a dot per row that is never the only sign: answered lately, long ago, not reached, not looked at', () => {
  const old = { state: { kind: 'card', at: iso(90), checked_at: iso(90), error: null } }
  const none = { state: { kind: 'unknown', at: null, checked_at: null, error: null } }
  const { el } = page(state({ directory: directory([direct('new'), direct('old', old), direct('down', failed()), direct('none', none)]) }))
  const dot = name => row(el, name).$('.brg-dot').getAttribute('class')
  assert.match(dot('new'), /is-ok/)
  for (const [name, kind] of [['old', 'is-old'], ['down', 'is-failed'], ['none', 'is-unknown']]) assert.ok(dot(name).includes(kind) && !dot(name).includes('is-ok'), name)
  assert.equal(new Set(['new', 'old', 'down', 'none'].map(n => seenIn(el, n))).size, 4)
  assert.equal(seenIn(el, 'none'), b.seen.unknown)
})

test('who can be asked and answers stands first, the order of the directory stays among equals', () => {
  const { el } = page(state({ directory: directory([direct('down', failed()), direct('b'), viaTeam('gone', failed()), direct('a')]) }))
  assert.deepEqual(rows(el.$('.brg-dir')), ['b', 'a', 'down', 'gone'])
})

test('one without an address stands folded at the bottom, with how to give it one', () => {
  const bare = id => entry({ key: `instance/${id}`, id, name: id, group: 'own', can_ask: false, routes: [], summary: 'A long purpose', state: { kind: 'no_address', at: null, checked_at: null, error: null } })
  const { el } = page(state({ directory: directory([bare('one'), bare('two'), entry()]) }))
  const fold = el.$('.brg-bare')
  assert.equal(fold.localName, 'details')
  assert.ok(!fold.hasAttribute('open') && fold.$('summary').textContent.includes(b.bare(2)))
  assert.ok(fold.textContent.includes('one') && fold.textContent.includes('infra/instances/') && fold.textContent.includes('a2a: ['))
  assert.ok(!words(el).includes(b.group.own), 'no heading over nothing')
  assert.ok(page(state({ directory: directory([bare('one')]) })).el.$('.brg-bare').hasAttribute('open'), 'nobody else there: open')
})
const words = el => el.textContent.replace(/\s+/g, ' ')

test('a declared address nobody lists is said in its row, not folded away', () => {
  const lost = entry({ key: 'instance/lost', id: 'lost', name: 'lost', group: 'own', can_ask: false, routes: [], state: { kind: 'unknown', at: null, checked_at: null, error: 'no source lists team/x for it alone' } })
  const { el } = page(state({ directory: directory([lost, entry()]) }))
  assert.equal(seenIn(el, 'lost'), b.seen.noRoute)
  assert.ok(!el.$('.brg-bare') && !el.$('input[value="instance/lost"]'))
})

test('a summary takes one line; the whole of it, the owner and every way open with a button', async () => {
  const long = 'Knows the archive, the release process and the test machines, and answers only after its owner said yes.'
  const { el } = page(state({ directory: directory([twoWays({ summary: long }), viaTeam('peer-b')]) }))
  const mine = row(el, 'Peer A')
  assert.equal(mine.$('.brg-sum').getAttribute('title'), long)
  const more = mine.$('.brg-more')
  assert.deepEqual([more.localName, more.getAttribute('aria-expanded'), more.getAttribute('aria-label')], ['button', 'false', b.details('Peer A')])
  assert.ok(!mine.$('.brg-details'))
  more.click()
  await waitFor(() => mine.$('.brg-details'))
  const said = mine.$('.brg-details').textContent.replace(/\s+/g, ' ')
  for (const x of [long, 'Someone', 'direct/peer-a', 'team/a', b.seen.failed(null, '2 min'), b.seen.broker('team', '1 min'), 'timeout', b.taken]) assert.ok(said.includes(x), x)
  assert.equal(more.getAttribute('aria-expanded'), 'true')
  assert.equal(more.closest?.('label') ?? null, null, 'the button chooses nobody')
})

test('all that answer, per group: at most ten, never a test system, and a second press lets go', () => {
  const list = [direct('a'), direct('b'), direct('down', failed()), viaTeam('t1', { environment: 'test', routes: [{ key: 'team/t1', via: 'team', kind: 'broker', environment: 'test' }] }),
    entry({ ...direct('mine'), group: 'own' })]
  const { el, c } = page(state({ directory: directory(list) }, { roundTests: true }, { to: ['direct/down'] }))
  click(button(el, b.pickAll(2)))
  assert.deepEqual(called(c, 'roundDraft'), [[{ to: ['direct/down', 'direct/a', 'direct/b'] }]])
  assert.ok(!button(el, b.pickAll(1)), 'one alone has its own box')
  const all = page(state({ directory: directory(list) }, {}, { to: ['direct/down', 'direct/a', 'direct/b'] }))
  click(button(all.el, b.unpickAll))
  assert.deepEqual(called(all.c, 'roundDraft'), [[{ to: ['direct/down'] }]])
  const many = Array.from({ length: 12 }, (_, i) => direct(`p-${i}`))
  const big = page(state({ directory: directory(many) }))
  click(button(big.el, b.pickAll(12)))
  assert.equal(called(big.c, 'roundDraft')[0][0].to.length, 10)
  assert.ok(off(button(page(state({ directory: directory(list) }, {}, { to: ['direct/a'], text: 'x', id: RID, sent: true })).el, b.pickAll(2))), 'on its way: nothing changes it')
})

test('how many are chosen, and a way to let go of all', () => {
  const none = page(state())
  assert.equal(none.el.$('.brg-picked').getAttribute('role'), 'status')
  assert.equal(none.el.$('.brg-picked').textContent.trim(), '')
  const { el, c } = page(state({}, {}, { to: ['direct/peer-a', 'team/peer-b', 'team/gone'] }))
  assert.equal(el.$('.brg-picked').textContent.trim(), b.picked(2))
  click(button(el, b.unpick))
  assert.deepEqual(called(c, 'roundDraft'), [[{ to: [] }]])
})

test('a search only where the list is long; a chosen one never hides behind it', () => {
  assert.ok(!page(state()).el.$('.brg-find'))
  const list = [...Array.from({ length: 11 }, (_, i) => direct(`p-${i}`)), viaTeam('needle', { summary: 'Runs the machines' }), direct('mine', { owner: 'Alex' })]
  const { el, c } = page(state({ directory: directory(list) }))
  const field = el.$('.brg-find')
  assert.equal(field.getAttribute('aria-label'), b.find)
  field.value = 'x'
  field.dispatch('input')
  assert.deepEqual(called(c, 'roundFind'), [['x']])
  const found = (q, to = []) => rows(page(state({ directory: directory(list) }, { roundFind: q }, { to })).el.$('.brg-dir'))
  assert.deepEqual([found('MACHINES'), found('alex'), found('team')], [['needle'], ['mine'], ['needle']])
  assert.deepEqual(found('needle', ['direct/p-3']), ['needle', 'p-3'].sort((a, z) => list.findIndex(e => e.id === a) - list.findIndex(e => e.id === z)))
  const nobody = page(state({ directory: directory(list) }, { roundFind: 'zzz' }))
  assert.ok(nobody.words().includes(b.noMatch))
  assert.ok(rows(page(state({}, { roundFind: 'zzz' })).el.$('.brg-dir')).length > 1, 'a short list has no search, so nothing filters it')
})

// ------------------------------------------------------------ the way a question takes

test('the row speaks of the way that answered, the box keeps the key of the Bridge', () => {
  const { el, c } = page(state({ directory: directory([twoWays(), viaTeam('peer-b')]) }))
  assert.equal(seenIn(el, 'Peer A'), b.seen.broker('team', '1 min'))
  el.$('input[value="direct/peer-a"]').dispatch('change')
  assert.deepEqual(called(c, 'roundDraft'), [[{ to: ['direct/peer-a'] }]])
})

test('the recipients carry the way that answered; without one, or from an older client, the first', () => {
  const part = (e, k) => logic.roundParts(directory([e]), [k])[0]
  assert.deepEqual([part(twoWays(), 'direct/peer-a').key, part(twoWays(), 'direct/peer-a').to, part(twoWays(), 'direct/peer-a').instead.key], ['team/a', 'direct/peer-a', 'direct/peer-a'])
  assert.equal(part(twoWays(), 'team/a').to, 'direct/peer-a', 'any of its ways names the Bridge')
  assert.deepEqual([part(twoWays({ route: undefined }), 'direct/peer-a').key, part(twoWays({ route: 'team/gone' }), 'direct/peer-a').key], ['direct/peer-a', 'direct/peer-a'])
  assert.equal(part(entry(), 'direct/peer-a').instead, null)
  assert.equal(logic.roundParts(directory([twoWays()]), ['direct/peer-a', 'team/a']).length, 1, 'one Bridge is one recipient')
})

test('the dialog names the way itself, why it is not the first one, and one that was not reached', () => {
  const parts = logic.roundParts(directory([twoWays(), direct('down', failed())]), ['direct/peer-a', 'direct/down'])
  const el = mount(html`<${ConfirmDialog} s=${state({}, { confirm: { kind: 'round', id: RID, text: 'Hello?', parts } })} c=${recorder()} />`)
  el.$('[role=dialog]').querySelector = sel => Object.assign(el.$(sel), { focus() {} })
  const to = el.$$('.brg-to li').map(words)
  assert.ok(to[0].includes('team/a') && to[0].includes(b.way.via('team')) && to[0].includes(b.dialog.instead(null)), to[0])
  assert.ok(to[1].includes('direct/down') && to[1].includes(b.way.direct) && /not reached/.test(to[1]), to[1])
  assert.ok(!to[0].includes('not reached'))
})

test('what is sent is the way the dialog showed, whatever the directory finds meanwhile', async () => {
  const server = { calls: [], data: { directory: directory([twoWays(), viaTeam('peer-b')]) } }
  const storage = {}
  const one = tab(server, storage)
  await one.acts.loadRounds()
  one.acts.roundDraft({ text: 'Which version?', to: ['direct/peer-a', 'team/peer-b'] })
  one.acts.roundReview(['direct/peer-a', 'team/peer-b'])
  const id = one.get().ui.confirm.id
  assert.deepEqual(one.get().ui.confirm.parts.map(p => p.key), ['team/a', 'team/peer-b'])
  server.data = { directory: directory([twoWays({ route: 'direct/peer-a' }), viaTeam('peer-b')]) }
  await one.acts.loadRounds()
  assert.deepEqual(one.get().ui.confirm.parts.map(p => p.key), ['team/a', 'team/peer-b'], 'an open dialog does not change')
  await one.acts.roundSend()
  assert.deepEqual(sends(server), [{ id, to: ['team/a', 'team/peer-b'], text: 'Which version?' }])
  assert.deepEqual(one.get().roundDraft.to, ['direct/peer-a', 'team/peer-b'], 'the draft keeps the Bridges')
})

test('the way changes between two tabs: still the same question with the same id', async () => {
  const server = { calls: [], data: { directory: directory([twoWays(), viaTeam('peer-b')]) } }
  const storage = {}
  const one = tab(server, storage)
  await one.acts.loadRounds()
  one.acts.roundDraft({ text: 'Which version?', to: ['direct/peer-a'] })
  one.acts.roundReview(['direct/peer-a'])
  const id = one.get().ui.confirm.id
  server.data = { directory: directory([twoWays({ route: 'direct/peer-a' }), viaTeam('peer-b')]) }
  const two = tab(server, storage)
  await two.acts.loadRounds()
  two.acts.roundReview(['direct/peer-a'])
  assert.deepEqual([two.get().ui.confirm.id, two.get().ui.confirm.parts[0].key], [id, 'direct/peer-a'])
  await one.acts.roundSend()
  const three = tab(server, storage)
  await three.acts.loadRounds()
  three.acts.roundReview(['direct/peer-a'])
  assert.equal(three.get().ui.confirm, undefined, 'it is out: no second dialog')
})

test('a click chooses by the key of the Bridge', () => {
  const { el, c } = page(state())
  el.$('input[value="team/peer-b"]').dispatch('change')
  assert.deepEqual(called(c, 'roundDraft'), [[{ to: ['team/peer-b'] }]])
})

test('at ten the next box is off, with the reason', () => {
  const entries = Array.from({ length: 11 }, (_, i) => viaTeam(`p-${i}`))
  const { el, words } = page(state({ directory: directory(entries) }, {}, { to: entries.slice(0, 10).map(e => e.key) }))
  assert.equal(off(el.$('input[value="team/p-10"]')), true)
  assert.equal(off(el.$('input[value="team/p-0"]')), false)
  assert.ok(words().includes(b.most(10)))
})

test('one that can be asked: the page speaks of that one and of no round', () => {
  const { el, words } = page(state({ directory: directory([entry(), ENTRIES[2]]) }, {}, { text: 'Hello?' }))
  assert.ok(button(el, b.askOne('Peer A')))
  assert.ok(!words().includes(b.askRound))
  assert.ok(!page(state({ directory: directory([ENTRIES[2]]) }, {}, { text: 'x' })).words().includes(b.askOne('peer-t')), 'a test system is never the one')
})

test('nobody known: what to do instead of an empty list', () => {
  const { words } = page(state({ directory: directory([]) }))
  assert.ok(words().includes(b.empty.title) && words().includes('infra/a2a-peers/'))
})

test('a source that failed says so with the age of its list', () => {
  const { words } = page(state({ directory: directory(ENTRIES, { sources: [{ name: 'team', ok: false, at: iso(120), error: 'timeout' }], warnings: ['two files claim direct/x'] }) }))
  assert.ok(words().includes(b.sourceOld('team', 2 * 3600000)) && words().includes('two files claim direct/x'))
})

// ------------------------------------------------------------ the question and its dialog

test('without a text or somebody chosen nothing can be reviewed; the button only opens the dialog', () => {
  assert.equal(off(button(page(state()).el, b.review(0))), true)
  assert.equal(off(button(page(state({}, {}, { to: ['direct/peer-a'] })).el, b.askOne('Peer A'))), true)
  const { el, c } = page(state({}, {}, { to: ['direct/peer-a', 'team/peer-b'], text: 'Hello?' }))
  click(button(el, b.review(2)))
  assert.equal(called(c, 'roundReview').length, 1)
  assert.equal(called(c, 'roundSend').length, 0)
})

test('the dialog names every recipient with way and environment and the whole text; only its button sends', async () => {
  const long = `${'A long question. '.repeat(120)}END`
  const parts = logic.roundParts(directory(), ['direct/peer-a', 'team/peer-b', 'team/peer-t'])
  const c = recorder()
  const el = mount(html`<${ConfirmDialog} s=${state({}, { confirm: { kind: 'round', id: RID, text: long, parts } })} c=${c} />`)
  // what overlays.js useFocusOnOpen asks of the dialog a moment later, which the small DOM here does not have
  let focused = null
  el.$('[role=dialog]').querySelector = sel => Object.assign(el.$(sel), { focus() { focused = sel } })
  const said = el.textContent
  for (const x of ['Peer A', b.way.direct, 'peer-b', 'peer-t', b.way.via('team'), b.env.prod, b.env.test, 'END']) assert.ok(said.includes(x), x)
  assert.equal(el.$('[role=dialog]').getAttribute('aria-modal'), 'true')
  assert.ok(el.$('[data-autofocus]').textContent.includes(b.back), 'Enter on opening sends nothing')
  await waitFor(() => focused === '[data-autofocus]')
  assert.equal(c.calls.length, 0)
  click(button(el, b.send(3)))
  assert.equal(called(c, 'roundSend').length, 1)
})

test('while it goes out the box is closed', () => {
  const { el, words } = page(state({ sending: [RID] }, {}, { to: ['direct/peer-a'], text: 'Hello?', id: RID, sent: true }))
  assert.equal(off(el.$('textarea')), true)
  assert.ok(words().includes(b.going))
  assert.ok(!button(el, b.askOne('Peer A')) || off(button(el, b.askOne('Peer A'))))
})

test('at 50 open rounds: the reason, that answered ones do not count, and the way to close one', () => {
  const { words } = page(state({ refused: [{ id: RID, code: 'too_many_open', message: 'x', maybe_out: false }] }, {},
    { to: ['direct/peer-a'], text: 'Hello?', id: RID, why: { code: 'too_many_open', message: 'x', maybe_out: false } }))
  assert.ok(words().includes(b.refused.too_many_open) && words().includes(b.notSent))
  assert.match(b.refused.too_many_open, /50/)
})

test('an error that proves nothing: look first, no new id by itself', () => {
  for (const code of ['storage', 'gone', 'unreadable', 'no_word']) {
    const { el, words, c } = page(state({}, {}, { to: ['direct/peer-a'], text: 'Hello?', id: RID, why: { code, message: 'why', maybe_out: true } }))
    assert.ok(words().includes(b.maybeOut), code)
    assert.ok(!words().includes(b.notSent), code)
    assert.equal(off(el.$('textarea')), true, `${code}: an edit would be a new question with a new id`)
    assert.ok(!button(el, b.askOne('Peer A')), code)
    assert.ok(!button(el, b.sendAfter), 'the way to the dialog comes after looking')
    click(button(el, b.lookFor))
    assert.deepEqual(c.calls.filter(x => x[0] !== 'loadRounds').map(x => x[0]), ['roundLook'], 'looking only reads')
  }
})

test('looked and not there: said so, the dialog with the same question, and a warning before a new one', async () => {
  const { el, words, c } = page(state({}, {}, { to: ['direct/peer-a'], text: 'Hello?', id: RID, why: { code: 'lost', message: '', maybe_out: true, looked: true } }))
  assert.ok(words().includes(b.notThere))
  click(button(el, b.sendAfter))
  assert.deepEqual(called(c, 'roundReview'), [[['direct/peer-a']]])
  click(button(el, b.looked))
  assert.deepEqual(called(c, 'roundAnew'), [], 'the first press only warns')
  await waitFor(() => words().includes(b.anewWarn))
  assert.match(b.anewWarn, /second/)
  click(button(el, b.anewSure))
  assert.deepEqual(called(c, 'roundAnew'), [[]])
})

test('a peer behind a broker that cannot be reached: the time is that of the broker, never of the peer', () => {
  const gone = viaTeam('peer-b', { state: { kind: 'unreachable', at: iso(120), checked_at: iso(1), error: 'timed out' } })
  const said = page(state({ directory: directory([entry(), gone]) })).words()
  assert.ok(said.includes(b.seen.failed('team', '1 min')) && said.includes(b.seen.brokerLast('team', '2 h')), said)
  assert.ok(!said.includes(b.seen.last('2 h')))
})

test('the German texts: German quotation marks, and an age that reads as one', () => {
  const de = text.TABLES.de.bridges
  assert.equal(de.quote('Hallo'), '„Hallo“')
  assert.equal(b.quote('Hello'), '“Hello”')
  assert.equal(de.sourceOld('team', 5 * 60000), 'team hat nicht geantwortet. Die Liste ist 5 Min. alt.')
  assert.equal(de.sourceOld('team', 3 * 86400000), 'team hat nicht geantwortet. Die Liste ist 3 Tage alt.')
  const src = fs.readFileSync(path.join(WEB, 'text-bridges.js'), 'utf8').split('\n  de: {')[1]
  assert.doesNotMatch(src, /["”‘]/)
  assert.doesNotMatch(fs.readFileSync(path.join(WEB, 'views/bridges.js'), 'utf8'), /[“”„]/, 'the marks come from the texts')
})

test('rounds the server left out are counted', () => {
  const { words } = page(state({ rounds: [round()], left_out: 12 }))
  assert.ok(words().includes(b.leftOut(12)))
})

test('once the question stands as a round, the page says so and puts the focus there', async () => {
  const saved = [document.querySelector, document.activeElement]
  const focused = []
  document.querySelector = sel => ({ focus: () => focused.push(sel), scrollIntoView() {} })
  document.activeElement = document.body
  try {
    const { c, words } = page(state({ rounds: [round()] }, { roundFocus: RID, roundSaid: true, roundOpen: RID, roundPane: 'rounds' }))
    assert.ok(words().includes(b.arrived))
    await waitFor(() => called(c, 'roundFocused').length === 1)
    assert.deepEqual(focused, [`.brg-round-head[data-round="${RID}"]`])
  } finally { [document.querySelector, document.activeElement] = saved }
})

// ------------------------------------------------------------ the draft

test('the draft: an edit makes it a new question, a retry of the same one keeps its id', () => {
  const d = { ...DRAFT, text: 'a', to: ['direct/peer-a'], id: RID }
  assert.equal(logic.roundEdit(d, { text: 'a' }).id, RID)
  assert.equal(logic.roundEdit(d, { text: 'b' }).id, null)
  assert.equal(logic.roundEdit(d, { to: ['team/peer-b'] }).id, null)
  assert.equal(logic.roundEdit({ ...d, sent: true }, { text: 'b' }).text, 'a', 'on its way: nothing changes it')
  assert.equal(logic.roundEdit({ ...d, why: { code: 'gone', maybe_out: true } }, { text: 'b' }).text, 'a')
  assert.deepEqual(logic.roundAnew({ ...d, why: { code: 'gone', maybe_out: true } }), { ...DRAFT, text: 'a', to: ['direct/peer-a'] })
})

test('what may have gone out is kept with the draft: a reload and a restarted server do not open it', () => {
  const kept = logic.roundDraftOf(JSON.stringify({ text: 'a', to: ['direct/peer-a'], id: RID, sent: false, why: { code: 'storage', maybe_out: true, looked: true } }))
  assert.deepEqual(kept.why, { code: 'storage', message: '', maybe_out: true, looked: true })
  assert.equal(logic.roundAfter(kept, data()).why.maybe_out, true)
  for (const why of [{ code: '<b>', maybe_out: true }, { code: 'storage', maybe_out: false }, 'x']) {
    assert.equal(logic.roundDraftOf(JSON.stringify({ text: 'a', to: [], id: RID, why })).why, null)
  }
  assert.equal(logic.roundDraftOf(JSON.stringify({ text: 'a', to: [], why: { code: 'lost', maybe_out: true } })).why, null, 'without an id nothing was sent')
})

test('the draft ends only once its round is there', () => {
  const d = { ...DRAFT, text: 'a', to: ['direct/peer-a'], id: RID, sent: true }
  assert.deepEqual(logic.roundAfter(d, data({ rounds: [round()] })), DRAFT)
  assert.equal(logic.roundAfter(d, data({ sending: [RID] })).sent, true)
  const refused = logic.roundAfter(d, data({ refused: [{ id: RID, code: 'too_many_open', message: 'm', maybe_out: false }] }))
  assert.deepEqual([refused.sent, refused.id, refused.text, refused.why.code], [false, RID, 'a', 'too_many_open'])
  assert.equal(logic.roundAfter(d, data({ refused: [{ id: RID, code: 'id_taken', message: 'm', maybe_out: false }] })).id, null)
  assert.equal(logic.roundAfter({ ...d, id: RID2 }, data({ rounds: [round()] })).text, 'a')
  // sent, and the server knows nothing of it (it went away in between): nobody can tell, so the box stays closed
  const lost = logic.roundAfter(d, data())
  assert.deepEqual([lost.sent, lost.id, lost.text, lost.why.code, lost.why.maybe_out], [false, RID, 'a', 'lost', true])
  assert.equal(logic.roundEdit(lost, { text: 'b' }).id, RID)
  assert.equal(logic.roundAfter({ ...d, sent: false }, data()).why, null, 'never sent: free')
  assert.equal(logic.roundAfter(DRAFT, data({ rounds: [round()] })), DRAFT)
  assert.equal(logic.roundAfter(d, data({ error: { code: 'storage', message: '' } })).sent, true, 'a list that could not be read says nothing')
})

test('a draft from the storage of the browser is checked, whatever stands there', () => {
  for (const raw of [null, '', '{', '[]', '1', '{"text":1,"to":"x"}']) assert.deepEqual(logic.roundDraftOf(raw), DRAFT, String(raw))
  const kept = logic.roundDraftOf(JSON.stringify({ text: 'x'.repeat(5000), to: ['direct/peer-a', '../x', 5, 'instance/archive'], id: 'nope', sent: 1, extra: 1 }))
  assert.deepEqual([kept.text.length, kept.to, kept.id, kept.sent, Object.keys(kept).length], [4000, ['direct/peer-a'], null, false, 5])
  assert.match(logic.roundId(), /^r-[0-9a-f]{16}$/)
  assert.notEqual(logic.roundId(), logic.roundId())
})

test('recipients come from the directory alone: a session, a row without address or a gone peer never passes', () => {
  assert.deepEqual(logic.roundParts(directory(), ['surface:1', 'instance/archive', 'team/gone', 'team/peer-b']).map(p => p.key), ['team/peer-b'])
})

// ------------------------------------------------------------ what came back

const open = (parts, over = {}, ui = {}) => page(state({ rounds: [round(parts, over)] }, { roundOpen: RID, ...ui }))

test('each state in words that say only what is known', () => {
  for (const [status, word] of Object.entries(b.status)) {
    assert.ok(open([part({ status, answer: null })]).words().includes(word), status)
    assert.doesNotMatch(word, /owner|approval|online/i)
  }
  assert.ok(open([part({ status: 'in_progress', note: { text: 'Waiting for the owner', at: iso(2), untrusted: true } })]).words()
    .includes(`${b.theySay}: “Waiting for the owner”`), 'their words are a quote')
})

test('failed: their own report, or a reason of ours in words; unclear can still change', () => {
  assert.ok(open([part({ status: 'failed', error: null, note: { text: 'disk full', at: iso(1), untrusted: true } })]).words().includes(b.theyFailed))
  const ours = open([part({ status: 'failed', error: { class: 'connection_refused', text: 'Errno 61' } })]).words()
  assert.ok(ours.includes('Errno 61') && !ours.includes(b.theyFailed))
  const unclear = open([part({ status: 'unclear', error: { class: 'broken', text: 'x' } })]).words()
  assert.ok(unclear.includes(b.unclearHint))
  assert.match(b.unclearHint, /24 hours|day/)
})

test('no usable task id: said as it is, never as if an answer were on its way', () => {
  for (const status of ['sent', 'in_progress', 'needs_you']) {
    const { words } = open([part({ status, ended_at: null, next_poll_at: null, error: { class: 'no_task_id', text: 'x' } })])
    assert.ok(words().includes(b.noTaskId), status)
    assert.ok(!words().includes(b.stillReading), status)
  }
  assert.ok(open([part({ status: 'in_progress', next_poll_at: iso(-5) })]).words().includes(b.stillReading))
})

test('text of the other side: no link, no button, no HTML', () => {
  const evil = '<img src=x onerror=alert(1)> [click](https://evil.example/a) https://evil.example/b\n\n- [x] done\n\n<button>go</button>'
  const { el } = open([part({ answer: answer(evil), note: { text: evil, at: iso(1), untrusted: true } })])
  const box = el.$('.brg-answer')
  assert.equal(['a', 'img', 'script'].flatMap(x => el.$$(x)).length, 0)
  assert.equal(box.$$('button').length, 0)
  assert.ok(box.textContent.includes('https://evil.example/a'), 'where it pointed stays readable')
  assert.ok(box.textContent.includes('<img src=x'))
  assert.ok(el.textContent.includes(b.untrusted))
})

test('the page has no way to hand an answer to a model', () => {
  const code = fs.readFileSync(path.join(WEB, 'views', 'bridges.js'), 'utf8')
  assert.doesNotMatch(code, /c\.(ask|sendChat|askAgent|toTab|speak)|speechSynthesis|dangerouslySetInnerHTML|innerHTML|href=\$\{[^}]*(answer|note|text)/)
})

test('unread comes from the files; opening a round reads it, a later answer is read by a click', () => {
  const s = state({ rounds: [round()], unread: 1 })
  const { el, c, words } = page(s)
  assert.ok(words().includes(b.unread(1)))
  click(el.$('.brg-round-head'))
  assert.deepEqual(called(c, 'roundOpen'), [[RID]])
  const { el: opened, c: c2 } = open([part({ answer: answer('x') })])
  click(button(opened, b.markRead))
  assert.deepEqual(called(c2, 'roundRead'), [[RID]])
  assert.ok(!button(open([part({ read_at: iso(1), answer: answer('x') })]).el, b.markRead))
})

test('closing: one that still waits asks once more, a finished one closes at once', () => {
  const waiting = open([part({ status: 'in_progress', ended_at: null, next_poll_at: iso(-1) })])
  click(button(waiting.el, b.close))
  assert.deepEqual(called(waiting.c, 'roundClose'), [])
  return settle().then(() => {
    click(button(waiting.el, b.closeSure))
    assert.deepEqual(called(waiting.c, 'roundClose'), [[[RID]]])
    const done = open([part({ read_at: iso(1) })])
    click(button(done.el, b.close))
    assert.deepEqual(called(done.c, 'roundClose'), [[[RID]]])
  })
})

test('many finished rounds stay folded, with a count, a way to more and one to close them', () => {
  const old = Array.from({ length: 30 }, (_, i) => round([part({ read_at: iso(1) })], { id: `r-${String(i).padStart(16, '0')}`, text: `Old question ${i}` }))
  const s = over => state({ rounds: [round([part({ status: 'sent', ended_at: null })], { text: 'Fresh one' }), ...old], more: 70 }, over)
  const folded = page(s({}))
  assert.ok(folded.words().includes('Fresh one') && !folded.words().includes('Old question 3'))
  assert.ok(folded.words().includes(b.earlier(100)))
  const { el, c } = page(s({ roundsEarlier: true }))
  assert.equal(el.$$('.brg-round').length, 31)
  click(button(el, b.more(70)))
  assert.deepEqual(called(c, 'roundsMore'), [[]])
  click(button(el, b.closeAll(30)))
  assert.equal(called(c, 'roundClose')[0][0].length, 30)
})

test('what needs the person stands first, with the way to the inbox for approvals', () => {
  const { el, words, c } = page(state({ unread: 2, rounds: [round([part({ answer: answer('x') }), part({ key: 'team/peer-b', status: 'needs_you' }), part({ key: 'team/x', status: 'failed', read_at: iso(1) })])] }))
  const top = el.$('.brg-needs')
  assert.ok(top.textContent.includes(b.unread(2)) && top.textContent.includes(b.wants(1)))
  assert.ok(words().includes(b.approvals))
  click(button(top, b.toInbox))
  assert.deepEqual(called(c, 'setPage'), [['briefing']])
})

test('a round file that cannot be read is named', () => {
  assert.ok(page(state({ unreadable: [RID2] })).words().includes(b.unreadable(1)))
})

test('the narrow page: a switch between asking and rounds that says where it stands', () => {
  const { el, c } = page(state({}, { roundPane: 'rounds' }))
  assert.equal(el.$('.brg').getAttribute('data-pane'), 'rounds')
  click(button(el.$('.brg-switch'), b.pane.ask))
  assert.deepEqual(called(c, 'roundPane'), [['ask']])
})

test('names: every box, field and region says what it is', () => {
  const { el } = page(state({ rounds: [round()] }))
  for (const box of el.$$('input[type=checkbox]')) assert.ok(box.getAttribute('aria-label') || box.parentNode.localName === 'label')
  assert.ok(el.$('textarea').getAttribute('aria-label') || el.$('label[for]'))
  assert.equal(el.$('.brg-round-head').getAttribute('aria-expanded'), 'false')
  assert.ok(el.$('[role=status]'))
})

test('the page loads when it opens and when the shared number moves', async () => {
  const c = recorder()
  const s = state()
  const draw = x => html`<${BridgesPage} s=${x} c=${c} />`
  const root = mount(draw(s))
  await waitFor(() => called(c, 'loadRounds').length === 1)
  redraw(root, draw({ ...s, now: s.now + 1000 }))
  await settle()
  assert.equal(called(c, 'loadRounds').length, 1, 'the clock alone asks for nothing')
  redraw(root, draw({ ...s, rounds: { rev: 2 } }))
  await waitFor(() => called(c, 'loadRounds').length === 2)
})

// ------------------------------------------------------------ what the page does (app.js spreads it into ctl)

/** A browser tab: its own store, and the storage it shares with the others. `server` counts what was asked of it */
function tab(server, storage = {}, ui = {}) {
  let s = { ...state({}, ui), roundDraft: logic.roundDraftOf(storage.draft ?? null) }
  const acts = views.bridges.roundActions({
    get: () => s, set: f => { s = f(s) }, setUi: p => { s = { ...s, ui: { ...s.ui, ...p } } },
    load: (k, or) => storage.draft ?? or, save: (k, v) => { storage.draft = v },
    act: async (verb, args) => { server.calls.push([verb, args]); return server.act ? server.act(verb, args) : { ok: true } },
    refusal: () => server.refusal ?? null, visible: () => server.visible !== false,
    rounds: async q => { server.asked = q; return server.down ? { ok: false, error: { code: 'network' } } : { ok: true, data: data(server.data) } }, problem: e => e.code })
  return { acts, get: () => s, storage }
}
const sends = server => server.calls.filter(x => x[0] === 'round_ask').map(x => x[1])
async function written(server, storage) {
  const one = tab(server, storage)
  await one.acts.loadRounds()
  one.acts.roundDraft({ text: 'Which version?', to: ['direct/peer-a', 'team/peer-b'] })
  return one
}

test('an entry that cannot be asked is no recipient, whatever keys the draft names', () => {
  const locked = viaTeam('peer-l', { can_ask: false })
  assert.deepEqual(logic.roundParts(directory([entry(), locked]), ['team/peer-l', 'instance/archive', 'direct/peer-a']).map(p => p.key), ['direct/peer-a'])
})

test('two presses send once, and only after the dialog', async () => {
  const server = { calls: [], data: {} }
  const one = await written(server)
  one.acts.roundSend()
  assert.equal(sends(server).length, 0, 'without the dialog nothing leaves')
  one.acts.roundReview(['direct/peer-a', 'team/peer-b'])
  assert.equal(sends(server).length, 0)
  const conf = one.get().ui.confirm
  await Promise.all([one.acts.roundSend(), one.acts.roundSend()])
  assert.deepEqual(sends(server), [{ id: conf.id, to: ['direct/peer-a', 'team/peer-b'], text: 'Which version?' }])
})

test('two tabs and a reload name the same question by the same id', async () => {
  const server = { calls: [], data: {} }
  const storage = {}
  const one = await written(server, storage)
  const two = await written(server, storage)          // open before the first one made the id, and not told of it yet
  one.acts.roundReview(['direct/peer-a', 'team/peer-b'])
  const id = one.get().ui.confirm.id
  assert.equal(two.get().roundDraft.id, null)
  two.acts.roundReview(['direct/peer-a', 'team/peer-b'])
  assert.equal(two.get().ui.confirm.id, id)
  await Promise.all([one.acts.roundSend(), two.acts.roundSend()])
  assert.deepEqual([...new Set(sends(server).map(x => x.id))], [id])
  const late = tab(server, storage)
  assert.equal(late.get().roundDraft.text, 'Which version?', 'a crash loses nothing')
  assert.equal(late.get().roundDraft.id, id)
})

test('the answer to the POST is lost and the server gone: nobody can tell, an edit makes no second question', async () => {
  const server = { calls: [], data: {}, act: () => { server.down = true; return null }, refusal: { code: 'network' } }
  const storage = {}
  const one = await written(server, storage)
  one.acts.roundReview(['direct/peer-a', 'team/peer-b'])
  const id = one.get().ui.confirm.id
  await one.acts.roundSend()
  await settle()
  one.acts.roundDraft({ text: 'Another?' })
  assert.deepEqual([one.get().roundDraft.id, one.get().roundDraft.text, one.get().roundDraft.why.maybe_out], [id, 'Which version?', true])
  const late = tab(server, storage)            // a reload, and a server that started anew and knows nothing yet
  server.down = false
  await late.acts.loadRounds()
  late.acts.roundDraft({ text: 'Another?' })
  assert.deepEqual([late.get().roundDraft.id, late.get().roundDraft.why.maybe_out], [id, true])
  server.data = { rounds: [round([part()], { id })] }
  await late.acts.loadRounds()
  assert.equal(server.asked.round, id)
  assert.deepEqual([late.get().roundDraft.text, late.get().roundDraft.why], ['', null])
})

test('a refusal of the server itself is an answer: nothing went out, the box is open', async () => {
  const server = { calls: [], data: {}, act: () => null, refusal: { code: 'invalid_argument' } }
  const one = await written(server)
  one.acts.roundReview(['direct/peer-a', 'team/peer-b'])
  await one.acts.roundSend()
  await settle()
  assert.deepEqual([one.get().roundDraft.sent, one.get().roundDraft.why], [false, null])
})

test('a read under way while the question goes out does not open the box again', async () => {
  let answered
  const server = { calls: [], data: {}, act: () => new Promise(r => { answered = r }) }
  const one = await written(server)
  one.acts.roundReview(['direct/peer-a', 'team/peer-b'])
  const going = one.acts.roundSend()
  await one.acts.loadRounds()
  assert.equal(one.get().roundDraft.sent, true)
  answered({ ok: true })
  await going
})

test('looking for what may have gone out only reads; not there, the dialog offers it under the same id', async () => {
  const server = { calls: [], data: {} }
  const one = await written(server)
  one.acts.roundReview(['direct/peer-a', 'team/peer-b'])
  const id = one.get().ui.confirm.id
  await one.acts.roundSend()
  server.data = { refused: [{ id, code: 'storage', message: 'disk full', maybe_out: true }] }
  await one.acts.loadRounds()
  one.acts.roundReview(['direct/peer-a', 'team/peer-b'])
  assert.equal(one.get().ui.confirm, null, 'no dialog before looking')
  server.down = true
  await one.acts.roundLook()
  assert.ok(!one.get().roundDraft.why.looked, 'a look that failed found nothing out')
  server.down = false
  await Promise.all([one.acts.roundLook(), one.acts.loadRounds()])
  await settle()
  assert.equal(one.get().roundDraft.why.looked, true)
  assert.equal(sends(server).length, 1, 'looking sent nothing')
  one.acts.roundReview(['direct/peer-a', 'team/peer-b'])
  const conf = one.get().ui.confirm
  assert.deepEqual([conf.id, conf.text, conf.again], [id, 'Which version?', true])
  assert.equal(sends(server).length, 1)
  await one.acts.roundSend()
  assert.deepEqual(sends(server).map(x => x.id), [id, id])
})

test('looking finds the round: the draft is done and the round opens', async () => {
  const server = { calls: [], data: {} }
  const storage = { draft: JSON.stringify({ text: 'a', to: ['direct/peer-a'], id: RID, why: { code: 'lost', maybe_out: true } }) }
  const one = tab(server, storage)
  server.data = { rounds: [round()] }
  await one.acts.roundLook()
  assert.deepEqual([one.get().roundDraft.text, one.get().ui.roundOpen, one.get().ui.roundPane, one.get().ui.roundFocus], ['', RID, 'rounds', RID])
  assert.deepEqual(sends(server), [])
})

test('after sending the page goes to the new round, and only in the tab that sent it', async () => {
  const server = { calls: [], data: {} }
  const storage = {}
  const one = await written(server, storage)
  const two = await written(server, storage)
  one.acts.roundReview(['direct/peer-a', 'team/peer-b'])
  const id = one.get().ui.confirm.id
  server.data = { sending: [id] }
  await one.acts.roundSend()
  await settle()
  assert.deepEqual([one.get().ui.roundFocus, one.get().ui.roundPane, one.get().roundDraft.sent], ['going', 'ask', true])
  server.data = { sending: [id], rounds: [round([part({ status: 'sending' })], { id })] }
  await Promise.all([one.acts.loadRounds(), two.acts.loadRounds()])
  assert.deepEqual([one.get().ui.roundOpen, one.get().ui.roundPane, one.get().ui.roundFocus, one.get().ui.roundSaid], [id, 'rounds', id, true])
  assert.notEqual(two.get().ui.roundOpen, id)
})

test('a round a link opened in a hidden tab is read once somebody looks', async () => {
  const server = { calls: [], data: { rounds: [round()] }, visible: false }
  const one = tab(server, {}, { roundOpen: RID })
  await one.acts.loadRounds()
  assert.deepEqual(server.calls, [])
  server.visible = true
  one.acts.roundSeen()
  one.acts.roundSeen()
  assert.deepEqual(server.calls, [['round_read', { id: RID }]])
})

test('a round opened by a click or a link is marked read, a read one is not marked again', async () => {
  const server = { calls: [], data: { rounds: [round(), round([part({ read_at: iso(1) })], { id: RID2 })] } }
  const one = tab(server)
  await one.acts.loadRounds()
  one.acts.roundOpen(RID2)
  assert.deepEqual(server.calls, [])
  one.acts.roundOpen(RID)
  assert.deepEqual(server.calls, [['round_read', { id: RID }]])
})

// ------------------------------------------------------------ colours and the demo

test('the styles stand under .brg and take every colour from a token', () => {
  const css = fs.readFileSync(path.join(WEB, 'bridges.css'), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '')
  assert.doesNotMatch(css, /#[0-9a-f]{3,8}\b|\brgba?\(|\bhsla?\(/i)
  for (const sel of css.split('}').map(x => x.split('{').at(-2)?.trim()).filter(x => x && !x.startsWith('@'))) {
    for (const one of sel.split(',')) assert.match(one.trim(), /^\.brg/, one)
  }
})

test('the demo answers the route and every verb of the page, and nothing leaves it', async () => {
  const t = mock.createMockTransport({ latency: 0 })
  const seen = []
  t.events({ rounds: p => seen.push(p), note() {}, hello() {}, state() {} }, () => {})
  const first = (await t.get('/api/rounds')).data
  assert.ok(first.directory.entries.length > 3 && first.rounds.length > 1 && first.unread > 0)
  const act = (verb, args) => t.post('/api/action', { verb, args })
  const keys = logic.roundParts(first.directory, ['direct/peer-a', ...first.directory.entries.flatMap(e => e.routes.map(r => r.key))].slice(0, 2)).map(p => p.key)
  assert.ok((await act('round_ask', { id: RID, to: keys.slice(0, 1), text: 'Hello?' })).ok)
  assert.ok((await act('round_ask', { id: RID, to: keys.slice(0, 1), text: 'Hello?' })).ok)
  await settle(20)
  const then = (await t.get('/api/rounds')).data
  assert.equal(then.rounds.filter(r => r.id === RID).length, 1)
  assert.ok(seen.length > 0)
  const unread = then.rounds.find(r => r.recipients.some(p => p.status === 'answered' && !p.read_at))
  await act('round_read', { id: unread.id })
  assert.ok((await t.get('/api/rounds')).data.rounds.find(r => r.id === unread.id).recipients.every(p => p.read_at || p.status !== 'answered'))
  await act('round_close', { ids: [RID] })
  assert.ok((await t.get('/api/rounds')).data.rounds.find(r => r.id === RID).closed_at)
  assert.ok((await act('round_poll', {})).ok)
})

// ------------------------------------------------------------ which page is on screen

function pageDoc(run) {
  const saved = globalThis.document
  const heard = []
  globalThis.document = { visibilityState: 'visible', addEventListener: (n, fn) => heard.push(fn), removeEventListener() {} }
  const show = v => { globalThis.document.visibilityState = v; heard.forEach(fn => fn()) }
  return Promise.resolve(run(show)).finally(() => { globalThis.document = saved })
}
function line() {
  const log = { opened: 0, closed: 0, posts: [], gets: 0, given: null }
  return [log, { get: async () => { log.gets += 1; return { ok: true, data: { n: log.gets } } }, post: async (p, body) => { log.posts.push(body); return { ok: true } },
    events: h => { log.opened += 1; log.given = h; return { close() { log.closed += 1 } } } }]
}

test('a tab opened in the background names its page once it is shown', () => pageDoc(show => {
  const [log, transport] = line()
  show('hidden')
  const a = api.createApi(transport)
  a.events({}, () => {})
  a.showing('@bridges')
  log.given.hello({ client: 'c1' })
  assert.deepEqual(log.posts, [{ client: 'c1', visible: false }])
  show('visible')
  assert.deepEqual(log.posts.at(-1), { client: 'c1', visible: true, page: '@bridges' })
  show('hidden')
  a.showing('@start')
  show('visible')
  assert.deepEqual(log.posts.at(-1), { client: 'c1', visible: true, page: '@start' }, 'it left Bridges while nobody looked')
  show('hidden')
  show('visible')
  assert.deepEqual(log.posts.at(-1), { client: 'c1', visible: true })
}))

test('the server hears when Bridges is on screen, on every new stream', () => pageDoc(() => {
  const [log, transport] = line()
  const a = api.createApi(transport)
  a.events({}, () => {})
  log.given.hello({ client: 'c1' })
  a.showing('@start')
  assert.deepEqual(log.posts, [], 'no other page is anybody\'s business')
  a.showing('@bridges')
  assert.deepEqual(log.posts.at(-1), { client: 'c1', visible: true, page: '@bridges' })
  log.given.hello({ client: 'c2' })
  assert.deepEqual(log.posts.at(-1), { client: 'c2', visible: true, page: '@bridges' })
  a.showing('@start')
  assert.deepEqual(log.posts.at(-1), { client: 'c2', visible: true, page: '@start' })
}))
