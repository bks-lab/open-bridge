// SPDX-License-Identifier: MIT
// Tests of the check-off block (scripts/web/checkoff.js and views/checkoff.js), no npm dependencies.
//
//   node --test scripts/tests/bridge_cockpit_checkoff.test.mjs
import test from 'node:test'
import assert from 'node:assert/strict'
import { cockpitState, loadCockpit, mount, waitFor } from './cockpit_render.mjs'

const { html, views, text, logic } = await loadCockpit()
const en = text.TABLES.en.checkoff
const de = text.TABLES.de.checkoff
const STEPS = [{ id: 'done', label: 'Erledigt' }, { id: 'outdated', label: 'Veraltet' }, { id: 'later', label: 'Später' }, { id: 'mine', label: 'Bleibt bei mir' }]
const row = (n, over = {}) => ({ index: n - 1, key: `item:p/s/r${n}`, row_id: `r${n}`, title: `Point ${n}`, detail: `why ${n}`, actions: STEPS, tone: null,
  check: { suggest: 'later', record: null, facts: [] }, ...over })
const rows = n => Array.from({ length: n }, (_, i) => row(i + 1))
const NONE = { answers: {}, skip: [] }

test('the picks: the suggestion unless answered, a left out point and one without an answer are not booked', () => {
  const points = logic.coPoints([row(1), row(2), row(3), row(4, { check: null }), { title: 'no steps', row_id: 'x' }])
  assert.equal(points.length, 4)
  const picks = logic.coPicks(points, { answers: { r1: 'done', r2: 'gone' }, skip: ['r3'] })
  assert.deepEqual(picks.map(x => [x.id, x.action]), [['r1', 'done'], ['r2', 'later']], 'a step the row no longer offers falls back')
  assert.deepEqual(logic.coSum(points, picks), [{ label: 'Erledigt', n: 1 }, { label: 'Später', n: 1 }])
})

test('a record: a task, an inbox item, a file of a folder; the row\'s own task without one', () => {
  const rec = record => logic.coRecord({ check: { record } })
  assert.deepEqual(rec('task:demo'), { kind: 'task', id: 'demo' })
  assert.deepEqual(rec('inbox:2026-a'), { kind: 'inbox', id: '2026-a' })
  assert.deepEqual(rec('file:apps/2026-11/x/STATUS.md'), { kind: 'file', id: 'apps', file: '2026-11/x/STATUS.md' })
  assert.deepEqual(logic.coRecord({ task: 't' }), { kind: 'task', id: 't' })
  assert.equal(rec(null), null)
})

test('a sentence as answers, numbers before or after the word', () => {
  const points = logic.coPoints(rows(8))
  const read = (s, w = de.words) => { const r = logic.coParse(s, points, w); return [r.answers, r.skip] }
  assert.deepEqual(read('passt, 3 ist erledigt, 5 auslassen'), [{ r3: 'done' }, ['r5']])
  assert.deepEqual(read('1, 2 und 4 veraltet'), [{ r1: 'outdated', r2: 'outdated', r4: 'outdated' }, []])
  assert.deepEqual(read('6 bis 8 später'), [{ r6: 'later', r7: 'later', r8: 'later' }, []])
  assert.deepEqual(read('6-8 bleibt bei mir'), [{ r6: 'mine', r7: 'mine', r8: 'mine' }, []])
  assert.deepEqual(read('erledigt: 3, 5; auslassen 2'), [{ r3: 'done', r5: 'done' }, ['r2']])
  assert.deepEqual(read('3 auslassen, 3 erledigt'), [{ r3: 'done' }, []], 'the last word on a point counts')
  assert.equal(logic.coParse('passt', points, de.words).n, 0)
  assert.equal(logic.coParse('12 erledigt', points, de.words).n, 0, 'no such point')
  assert.equal(logic.coParse('3 unerledigt', points, de.words).n, 0, 'part of another word is no answer')
  assert.deepEqual(read('2 leave out', en.words), [{}, ['r2']])
})

/** The block mounted with a controller that books like the server: a booked row leaves the list */
function block(items, fail = []) {
  globalThis.localStorage?.clear?.()
  const calls = []
  const c = new Proxy({}, { get: (_, p) => (typeof p === 'symbol' || p === 'then' ? undefined : async (...a) => {
    calls.push([p, ...a])
    if (p === 'checkoffBook') { const done = a[2].map(x => x.id).filter(id => !fail.includes(id)); return { done, undo: done.map(id => ({ undo: id })) } }
    return p === 'taskFile' ? { ok: true, data: { text: '---\nstatus: sent\n---\n# The file' } } : undefined
  }) })
  const section = { id: 's', kind: 'command', view: 'checkoff', title: 'S', status: 'ok', items, count: items.length, total: items.length, more: 0, empty: 'none' }
  const page = { id: 'p', title: 'P', sections: [section] }
  const s = cockpitState(Date.now())
  const el = mount(html`<${views.pages.PageSection} page=${page} section=${section} s=${s} c=${c} />`)
  return { el, calls, btn: w => el.$$('button').find(b => b.text().includes(w)) }
}

test('one button books every point but the ones left out, by row id, and offers one take back', async () => {
  const { el, calls, btn } = block(rows(3))
  const t = text.T().checkoff
  assert.equal(el.$$('.co-point').length, 3)
  assert.ok(btn(t.book(3, true)))
  el.$$('.co-point')[0].$$('.co-answer')[0].click()
  el.$$('.co-point')[1].$$('button').find(b => b.text().includes(t.skip)).click()
  await waitFor(() => btn(t.book(2, false)))
  btn(t.book(2, false)).click()
  await waitFor(() => el.$('.co-last'))
  const [, page, section, picks] = calls.find(x => x[0] === 'checkoffBook')
  assert.deepEqual([page, section, picks.map(x => [x.id, x.action])], ['p', 's', [['r1', 'done'], ['r3', 'later']]])
  assert.deepEqual(el.$$('.co-title').map(x => x.text().includes('Point 2')), [true], 'only what was left out stands there, before the section is read again')
  btn(t.undo).click()
  await waitFor(() => calls.some(x => x[0] === 'checkoffUndo'))
  assert.equal(calls.find(x => x[0] === 'checkoffUndo')[1].length, 2)
  await waitFor(() => el.$$('.co-point').length === 3)
})

test('the picked answer says what it does, before anything is booked', async () => {
  const steps = [{ id: 'done', label: 'Done', does: 'Closes it.' }, { id: 'later', label: 'Later' }]
  const { el } = block([row(1, { actions: steps, check: { suggest: null, record: null, facts: [] } })])
  assert.equal(el.$('.co-does'), null, 'nothing picked, nothing said')
  assert.equal(el.$$('.co-answer')[0].getAttribute('title'), 'Closes it.')
  el.$$('.co-answer')[0].click()
  await waitFor(() => el.$('.co-does')?.text() === 'Closes it.')
  el.$$('.co-answer')[1].click()
  await waitFor(() => !el.$('.co-does'))
})

test('a point that could not be booked is said', async () => {
  const { el, btn } = block(rows(2), ['r2'])
  btn(text.T().checkoff.book(2, true)).click()
  await waitFor(() => el.$('.co-failed'))
  assert.ok(el.$('.co-failed').text().includes('1'))
})

test('the title opens the facts, Record the file in place of the block, and back keeps the answers', async () => {
  const { el, btn } = block([row(1, { check: { suggest: 'later', record: 'file:apps/x/STATUS.md', facts: [{ label: 'Goal', text: 'A goal' }] } }), row(2)])
  const t = text.T().checkoff
  assert.equal(el.$('.co-facts'), null)
  el.$('.co-title').click()
  await waitFor(() => el.$('.co-facts'))
  assert.ok(el.$('.co-facts').text().includes('A goal'))
  el.$$('.co-answer')[0].click()
  await waitFor(() => el.$$('.co-answer')[0].getAttribute('aria-pressed') === 'true')
  btn(t.record).click()
  await waitFor(() => el.$('.co-file')?.text().includes('The file'))
  assert.equal(el.$$('.co-point').length, 0)
  btn(t.back).click()
  await waitFor(() => el.$$('.co-point').length === 2)
  assert.equal(el.$$('.co-answer')[0].getAttribute('aria-pressed'), 'true')
})

test('the same step with another word per point is counted and read by its word', () => {
  const wait = who => [...STEPS, { id: 'waiting', label: `Liegt bei ${who}` }]
  const points = logic.coPoints([row(1, { actions: wait('Ana') }), row(2, { actions: wait('Ben') })])
  const state = { answers: { r1: 'waiting', r2: 'waiting' }, skip: [] }
  assert.deepEqual(logic.coSum(points, logic.coPicks(points, state)), [{ label: 'Liegt bei Ana', n: 1 }, { label: 'Liegt bei Ben', n: 1 }])
  assert.deepEqual(logic.coParse('1 liegt bei Ana', points, de.words).answers, { r1: 'waiting' })
})

const OWN = [...STEPS, { id: 'other', label: 'Anders …', text: true }]
test('own words stand before the fixed answers and go with their step', () => {
  const points = logic.coPoints([row(1, { actions: OWN }), row(2)])
  assert.deepEqual([points[0].own.id, points[0].steps.length, points[1].own], ['other', 4, null])
  const picks = logic.coPicks(points, { answers: { r1: 'done' }, skip: [], texts: { r1: ' Ben has it ', r2: 'ignored' } })
  assert.deepEqual(picks.map(x => [x.action, x.text]), [['other', 'Ben has it'], ['later', undefined]])
  assert.deepEqual(logic.coSum(points, picks), [{ label: 'Später', n: 1 }, { label: 'Anders …', n: 1 }])
})

test('the chat bar: a question is asked in the point, anything else is its answer', async () => {
  for (const q of ['Hat Ben geantwortet?', 'was fehlt hier', 'prüf die Mails']) assert.ok(logic.coAsks(q, de.words), q)
  for (const a of ['hat Ana, Mitte Januar nachfragen', 'liegt bei Ben', 'kann weg']) assert.ok(!logic.coAsks(a, de.words), a)
  const { el, calls, btn } = block([row(1, { actions: OWN, ask: true })])
  const t = text.T().checkoff
  const write = async v => {
    const box = el.$('.co-own').$('input')
    box.value = v
    box.dispatch('input')
    await waitFor(() => !btn(t.send).disabled)
    btn(t.send).click()
  }
  el.$('.co-title').click()
  await waitFor(() => el.$('.co-own'))
  await write('Ben has it, ask again in January')
  await waitFor(() => el.$('.co-words'))
  assert.ok(!calls.some(x => x[0] === 'checkoffAsk'), 'an answer asks nobody')
  await write('What is missing?')
  await waitFor(() => calls.some(x => x[0] === 'checkoffAsk'))
  assert.deepEqual(calls.find(x => x[0] === 'checkoffAsk').slice(1, 3), ['r1', 'What is missing?'])
  btn(t.book(1, true)).click()
  await waitFor(() => calls.some(x => x[0] === 'checkoffBook'))
  assert.equal(calls.find(x => x[0] === 'checkoffBook')[3][0].text, 'Ben has it, ask again in January')
})

test('without the work tab in the bar the page of the block stands in its place, and what Work through held stands under its folder', () => {
  const page = (id, view, over = {}) => ({ id, title: id, group: 'main', sections: [{ id, kind: 'command', view, rows: [] }], ...over })
  const model = { pages: [page('ops', 'list'), page('block', 'checkoff'), page('work', 'list', { group: 'work', sections: [{ id: 'tasks', kind: 'tasks', rows: [] }] })] }
  const s = tab => cockpitState(undefined, { model, tabs: { tabs: [] }, sessions: { runs: [] }, work: { view: 'flow', views: ['files', 'flow'], flow: { enabled: true }, ...tab } })
  const on = views.nav.pageOrder(s({})), off = views.nav.pageOrder(s({ tab: false }))
  assert.deepEqual(on.slice(0, 2), ['@start', 'briefing'])
  assert.ok(on.indexOf('block') > on.indexOf('ops') && !on.includes('@sessions'))
  assert.deepEqual(off.slice(0, 2), ['@start', 'block'])
  assert.ok(!off.includes('briefing') && off.includes('@files') && !off.includes('@sessions'))
  assert.deepEqual(views.nav.subPagesOf(s({ tab: false }), '@chat'), ['@sessions'])
  assert.deepEqual(views.nav.subPagesOf(s({}), '@chat'), [])
  assert.equal(off.filter(x => x === 'block').length, 1)
})

test('without the work tab the task check stands under the Files, and Jev never has a tab', () => {
  const work = { id: 'work', title: 'work', group: 'work', jev: true, sections: [{ id: 'inbox', kind: 'inbox', items: [{ inbox: 'i' }], total: 1 }, { id: 'tasks', kind: 'tasks', items: [{ task: 't' }], total: 1 }] }
  const s = tab => cockpitState(undefined, { model: { pages: [work] }, tabs: { tabs: [] }, sessions: { runs: [] }, jev: { enabled: true, ready: true }, work: { view: 'due', flow: { enabled: false }, ...tab } })
  const on = views.nav.pageOrder(s({})), off = views.nav.pageOrder(s({ tab: false }))
  assert.ok(!on.includes('@check') && !on.includes('@jev'))
  assert.ok(!off.includes('@check') && !off.includes('@jev'))
  assert.deepEqual(views.nav.subPagesOf(s({ tab: false }), '@files'), ['@check'])
  assert.equal(views.nav.parentOf(s({}), '@check'), null, 'the work page holds it')
  assert.equal(logic.jevInWork(s({})), true)
  assert.equal(logic.jevInWork(s({ tab: false })), false, 'a way to Jev opens its own page, not a view of a tab nobody sees')
  assert.equal(views.nav.reviewHomeOf(s({ tab: false })), null)
})

test('the hint says a suggestion stands on every point only where that is so', () => {
  const t = text.T().checkoff
  assert.ok(block(rows(2)).el.text().includes(t.hint))
  const some = block([row(1), row(2, { check: null })]).el.text()
  assert.ok(some.includes(t.hintSome) && !some.includes(t.hint))
  const none = block([row(1, { check: null })]).el.text()
  assert.ok(none.includes(t.hintNone) && !none.includes(t.hintSome))
})

// ---------------------------------------------------------------- what is open and not in the block

const NOW = Date.UTC(2026, 11, 29, 10)
const REST = { buckets: [{ id: 'do', title: 'Do' }, { id: 'plan', title: 'Plan' }, { id: 'delegate', title: "I'll do" }, { id: 'waiting', title: 'Waiting on others' }],
  aside: { later: 3, list: 2, done_today: 1 },
  sections: [
    { id: 'now', rows: [{ key: 'inbox:a', bucket: 'do', title: 'Sign the report', inbox_id: 'a', due: '2026-12-31', why: ['due 31 Dec'] },
      { key: 'inbox:b', bucket: 'do', title: 'In the block already', inbox_id: 'b', why: [] }] },
    { id: 'work', rows: [{ key: 'task:c', bucket: 'plan', title: 'Plan the talk', task: 'c', due: '2027-03-01', why: [] },
      { key: 'task:d', bucket: 'tasks', title: 'A running task', task: 'd', why: [] },
      { key: 'inbox:e', bucket: 'waiting', title: 'Ben answers', inbox_id: 'e', due: '2026-12-30', why: [] }] },
    { id: 'track', rows: [{ key: 'item:gh/1', bucket: 'plan', title: 'An issue of a board', why: [] }] }] }

test('the rest: every open point once in its bucket, without those of the block and without the boards', () => {
  const rest = logic.coRest(REST, [{ record: { kind: 'inbox', id: 'b' } }], NOW)
  assert.deepEqual(rest.groups.map(g => [g.id, g.rows.map(r => r.title)]), [['do', ['Sign the report']], ['plan', ['Plan the talk']], ['waiting', ['Ben answers']], ['other', ['A running task']]])
  assert.equal(rest.n, 4)
  assert.equal(rest.soon, 1, 'due within a week; what waits on others is not counted')
  assert.deepEqual([rest.later, rest.list], [3, 2])
  assert.deepEqual(logic.coRest(REST, [], NOW).groups[0].rows[0].record, { kind: 'inbox', id: 'a' })
  assert.equal(logic.coRest(null, [], NOW).n, 0)
})

function restBlock(over = {}, items = []) {
  globalThis.localStorage?.clear?.()
  const section = { id: 's', kind: 'command', view: 'checkoff', title: 'S', status: 'ok', items, count: items.length, total: items.length, more: 0, empty: 'nothing today' }
  const page = { id: 'p', title: 'P', sections: [section] }
  const s = cockpitState(NOW, { model: { ...REST, pages: [page] }, work: { tab: false, flow: { enabled: false } }, ...over })
  return mount(html`<${views.pages.PageSection} page=${page} section=${section} s=${s} c=${new Proxy({}, { get: () => () => undefined })} />`)
}

test('an empty block still says what is open; the list stays folded until asked for', async () => {
  const t = text.T().checkoff
  const el = restBlock()
  assert.ok(el.text().includes('nothing today') && el.text().includes(t.rest(5, 1)))
  assert.equal(el.$$('.co-rest-row').length, 0)
  el.$('.co-rest-toggle').click()
  await waitFor(() => el.$$('.co-rest-row').length === 5)
  assert.ok(el.text().includes(t.restAside(3, 2)))
  el.$('.co-rest-toggle').click()
  await waitFor(() => el.$$('.co-rest-row').length === 0)
})

test('without buckets from the profile the list still names them', async () => {
  const el = restBlock({ model: { sections: REST.sections, pages: [] } })
  el.$('.co-rest-toggle').click()
  await waitFor(() => el.$$('.co-rest h3').length === 4)
  const d = text.T().flow.buckets.defaults
  assert.deepEqual(el.$$('.co-rest h3').map(h => h.text().replace(/\s*\d+$/, '')), [d.do.title, d.plan.title, d.waiting.title, text.T().checkoff.restOther])
})

test('with the work tab in the bar the block does not repeat what that tab shows', () => {
  assert.equal(restBlock({ work: { flow: { enabled: false } } }).$('.co-rest'), null)
})

test('the chat tab can leave the bar and stays reachable', () => {
  const s = rooms => cockpitState(undefined, { model: { pages: [] }, tabs: { tabs: [] }, sessions: { runs: [] }, work: { flow: { enabled: false } }, rooms })
  assert.ok(views.nav.pageOrder(s({ layout: 'classic' })).includes('@chat'))
  const off = s({ layout: 'classic', tab: false })
  assert.ok(!views.nav.pageOrder(off).includes('@chat') && !views.nav.pageOrder(off).includes('@sessions'))
  assert.equal(views.nav.chatTabOn(off), false)
})
