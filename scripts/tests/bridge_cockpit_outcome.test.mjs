// SPDX-License-Identifier: MIT
// Tests of the block Goal, Steps (or Parts), Results between the card of a task and its tabs (scripts/web/views/outcome.js,
// its rules in flow.js), no npm dependencies.
//
//   node --test scripts/tests/bridge_cockpit_outcome.test.mjs
//
// It says at a glance what the task is for, where it stands and what came out of it. A state GitHub did not give is
// said to be unknown, never green.
import test from 'node:test'
import assert from 'node:assert/strict'
import { cockpitState, loadCockpit, mount, recorder, redraw, settle } from './cockpit_render.mjs'

const { html, views, text, logic, mock } = await loadCockpit()
const { Outcome } = views.outcome
const en = text.TABLES.en.flow.outcome
const NOW = new Date(2026, 9, 9, 12, 0, 0).getTime()

const step = (done, t) => ({ done, text: t })
const code = (ref, over = {}) => ({ id: ref, kind: 'code', filters: ['code'], text: ref,
  links: [{ kind: 'web', href: `https://github.com/${ref.replace('#', '/issues/')}` }], ...over })
const pull = (ref, over = {}) => code(ref, { links: [{ kind: 'web', href: `https://github.com/${ref.replace('#', '/pull/')}` }], ...over })
const doc = (path, state = 'new') => ({ id: `${path}${state}`, kind: 'doc', filters: ['docs'], text: path, at: '2026-10-08T09:00:00',
  doc: { path, state }, links: [{ kind: 'doc', slug: 'a', path }] })
const gh = (ref, over = {}) => ({ ok: true, ref, type: 'pr', title: `Title of ${ref}`, url: `https://github.com/${ref.replace('#', '/pull/')}`,
  state: 'open', draft: false, fetched_at: '2026-10-09T09:38:00Z', pr: { review: null, mergeable: 'mergeable', checks: { state: 'success', total: 3, failing: [], running: [] } }, ...over })

const row = { key: 'task:a', task: 'a', title: 'Task a', status: 'doing', bucket: 'tasks', card: { goal: 'A goal in one sentence.' } }
const x = { id: 'task:a', kind: 'row', group: 'tasks', row }
const page = ({ steps = '', rows = [], goal = 'A goal in one sentence.', parts = null, inbox = [] } = {}) => cockpitState(NOW, { now: NOW, ui: { busy: {} },
  details: { inbox: {}, task: { a: { status: 'ok', data: { card: { goal }, sections: [{ heading: 'Next', text: steps }], parts, inbox } } },
    activity: { 'task:a': { status: 'ok', data: { rows } } } } })
const asking = answers => {
  const c = recorder()
  const asked = []
  return { asked, c: new Proxy(c, { get: (o, p) => (p === 'github' ? ref => { asked.push(ref); return Promise.resolve(answers(ref)) } : o[p]) }) }
}
const show = async (s, c, point = x) => { const el = mount(html`<${Outcome} x=${point} s=${s} c=${c} />`); for (let i = 0; i < 12; i++) await settle(); return el }

test('steps: the last done one, the next one, the open ones after it, the older done ones folded', () => {
  const g = logic.stepsGlance([step(true, 'one'), step(true, 'two'), step(false, 'three'), step(true, 'four'), step(false, 'five')])
  assert.deepEqual([g.done, g.total], [3, 5])
  assert.deepEqual(g.before.map(s => s.text), ['one', 'two'])
  assert.equal(g.last.text, 'four')
  assert.equal(g.next.text, 'three')
  assert.deepEqual(g.rest.map(s => s.text), ['five'])
  assert.equal(logic.stepsGlance([]), null, 'no list, no part')
  const all = logic.stepsGlance([step(true, 'one')])
  assert.deepEqual([all.last.text, all.next, all.before.length], ['one', null, 0])
  const many = logic.stepsGlance(Array.from({ length: 12 }, (_, i) => step(false, `s${i}`)))
  assert.equal(many.rest.length + 1 + many.more, 12)
  assert.ok(many.more > 0, 'a long list is cut, the count says how many')
})

test('results: each reference and file once, no commit, pull requests by address first, at most six asked', () => {
  const o = logic.outcomesOf({ rows: [doc('deliverables/a.md', 'changed'), code('o/r#1'), pull('o/r#2'), code('o/r#1'),
    { ...code('x'), text: 'o/r@abc1234' }, doc('deliverables/a.md'), doc('deliverables/b.pdf')] })
  assert.deepEqual(o.refs.map(r => [r.ref, r.pull]), [['o/r#2', true], ['o/r#1', false]])
  assert.deepEqual(o.docs.map(d => d.path), ['deliverables/a.md', 'deliverables/b.pdf'])
  const many = logic.outcomesOf({ rows: Array.from({ length: 9 }, (_, i) => pull(`o/r#${i + 1}`)) })
  assert.equal(many.refs.length, 6)
  assert.equal(many.more, 3)
  assert.deepEqual(logic.outcomesOf(null), { refs: [], docs: [], more: 0, moreDocs: 0 })
})

test('a pull request named in the text of STATUS.md counts too, each once, whatever the brackets around it', () => {
  const detail = { sections: [{ heading: 'State', text: 'Done in [#7](https://github.com/o/r/pull/7), see o/r#8 and (https://github.com/o/r/pull/7).' },
    { heading: 'Next', text: 'Not a reference: color #123456, a/b, https://github.com/o/r/pull/9/files' }] }
  const o = logic.outcomesOf({ rows: [code('o/r#8')] }, detail)
  assert.deepEqual(o.refs.map(x => [x.ref, x.pull, x.href]), [['o/r#7', true, 'https://github.com/o/r/pull/7'],
    ['o/r#9', true, 'https://github.com/o/r/pull/9'], ['o/r#8', false, 'https://github.com/o/r/issues/8']])
})

test('an address that says pull request wins over the short form of the same reference', () => {
  const o = logic.outcomesOf({ rows: [code('o/r#7')] }, { sections: [{ text: 'https://github.com/o/r/pull/7' }] })
  assert.deepEqual(o.refs.map(x => [x.ref, x.pull]), [['o/r#7', true]])
})

test('many files: the newest five, the rest counted', () => {
  const o = logic.outcomesOf({ rows: Array.from({ length: 20 }, (_, i) => doc(`deliverables/${i}.md`)) })
  assert.deepEqual([o.docs.length, o.moreDocs, o.docs[0].path], [5, 15, 'deliverables/0.md'])
})

test('the state of a pull request in one word, the thing to act on first, unknown is never green', () => {
  const st = over => logic.pullStand(gh('o/r#1', over))
  const pr = over => ({ pr: { ...gh('o/r#1').pr, ...over } })
  assert.deepEqual(st({ state: 'merged' }), { id: 'merged', token: 'success', rank: 2 })
  assert.equal(st({ state: 'closed' }).id, 'closed')
  assert.equal(st({ draft: true }).id, 'draft')
  assert.equal(st(pr({ mergeable: 'conflicting', review: 'approved' })).id, 'conflict')
  assert.equal(st(pr({ checks: { state: 'failure', total: 3, failing: ['x'], running: [] }, review: 'approved' })).id, 'failing')
  assert.equal(st(pr({ review: 'changes_requested' })).id, 'changes')
  assert.equal(st(pr({ review: 'review_required' })).id, 'review')
  assert.equal(st(pr({ review: 'approved' })).id, 'approved')
  assert.equal(st({}).id, 'open')
  for (const none of [null, undefined, { ok: false }, gh('o/r#1', { state: 'something' })]) {
    assert.equal(logic.pullStand(none).id, 'unknown')
    assert.notEqual(logic.pullStand(none).token, 'success')
  }
  assert.notEqual(logic.pullStand(gh('o/r#1', { state: 'merged', stale: 'budget' })).token, 'success', 'an old state is not shown green')
})

test('the block: goal, steps and results, an issue is no result, open ones first', async () => {
  const { c, asked } = asking(ref => ({ ok: true, data: ref === 'o/r#1' ? gh(ref, { type: 'issue', pr: undefined })
    : ref === 'o/r#2' ? gh(ref, { state: 'merged' }) : gh(ref) }))
  const el = await show(page({ steps: '- [x] First\n- [ ] Second\n- [ ] Third', rows: [code('o/r#1'), pull('o/r#2'), code('o/r#3'), doc('deliverables/report.md')] }), c)
  const said = el.text()
  assert.match(said, /A goal in one sentence\./)
  assert.match(said, new RegExp(en.stepsOf(1, 3)))
  assert.equal(el.$('.fo-step.is-next').text().includes('Second'), true)
  assert.deepEqual(el.$$('.fo-title').map(n => n.text()), ['Title of o/r#3', 'Title of o/r#2', 'report.md'])
  assert.doesNotMatch(said, /Title of o\/r#1/)
  assert.deepEqual([...asked].sort(), ['o/r#1', 'o/r#2', 'o/r#3'], 'each asked once')
})

test('GitHub does not answer: the link stays and says that its state is unknown', async () => {
  const { c } = asking(() => ({ ok: false, error: { message: 'no network' } }))
  const el = await show(page({ rows: [pull('o/r#2')] }), c)
  assert.equal(el.$('.fo-title').getAttribute('href'), 'https://github.com/o/r/pull/2')
  assert.match(el.$('.fo-state').text(), new RegExp(en.stand.unknown))
  assert.equal(el.$('.fo-state .tk-success'), null)
})

test('a short reference GitHub does not know is not called a pull request, only counted as not checked', async () => {
  const { c } = asking(() => ({ ok: false, error: { message: 'no such number' } }))
  const el = await show(page({ rows: [code('o/r#764'), pull('o/r#2')] }), c)
  assert.deepEqual(el.$$('.fo-title').map(n => n.text()), ['o/r#2'])
  assert.match(el.text(), new RegExp(en.moreRefs(1)))
})

test('a call that throws reads as unknown too, and the next one is still asked', async () => {
  const { c, asked } = asking(ref => { if (ref === 'o/r#2') throw new Error('gone'); return { ok: true, data: gh(ref) } })
  const el = await show(page({ rows: [pull('o/r#2'), pull('o/r#3')] }), c)
  assert.deepEqual(asked, ['o/r#2', 'o/r#3'])
  assert.equal(el.$$('.fo-row').length, 2)
})

test('a missing part stays out, and with nothing to say so does the block', async () => {
  const { c } = asking(() => null)
  const goal = await show(page({}), c)
  assert.equal(goal.$$('.fo-part').length, 1)
  const none = await show(page({ goal: null }), c, { ...x, row: { ...row, card: null } })
  assert.equal(none.$('.fo'), null)
})

test('only a task has the block: no inbox item, no finished run', async () => {
  const { c } = asking(() => null)
  const item = { ...x, row: { ...row, key: 'inbox:1', inbox_id: '1' } }
  assert.equal((await show(page({}), c, item)).$('.fo'), null)
  assert.equal((await show(page({}), c, { ...x, group: 'read' })).$('.fo'), null)
})

test('both languages word every state', () => {
  for (const lang of ['en', 'de']) {
    const o = text.TABLES[lang].flow.outcome
    for (const id of ['merged', 'closed', 'draft', 'conflict', 'failing', 'changes', 'review', 'approved', 'open', 'unknown', 'loading']) assert.ok(o.stand[id], `${lang} ${id}`)
  }
})

test('a point that asks folds the block to one line, its answers and tabs come first; nothing is asked of GitHub until it opens', async () => {
  const { c, asked } = asking(ref => ({ ok: true, data: gh(ref) }))
  const el = await show(page({ steps: '- [x] First\n- [ ] Second', rows: [pull('o/r#2')] }), c, { ...x, kind: 'tab', group: 'asks' })
  assert.equal(el.$$('.fo-part').length, 0)
  const line = el.$('.fo-toggle')
  assert.equal(line.getAttribute('aria-expanded'), 'false')
  assert.match(line.text(), new RegExp(en.stepsOf(1, 2)))
  assert.equal(line.$('.fo-goal').text(), 'A goal in one sentence.')
  assert.deepEqual(asked, [])
  line.click()
  for (let i = 0; i < 12; i++) await settle()
  assert.equal(el.$('.fo-toggle').getAttribute('aria-expanded'), 'true')
  assert.equal(el.$$('.fo-part').length, 3)
  assert.deepEqual(asked, ['o/r#2'])
})

// ---------------------------------------------------------------- a task that several agents build: its parts

/** What details.py parts_of sends for a list that holds (lib/parts.py overview) */
const partsOf = (...list) => ({ list: list.map(p => ({ what: `What ${p.id} delivers`, ...p, ...(p.pr ? { url: `https://github.com/${p.pr.replace('#', '/pull/')}` } : {}) })),
  done: list.filter(p => p.state === 'done').length, total: list.filter(p => p.state !== 'dropped').length, can_start: [], waits_for_you: [], problem: null })
const EVERY = partsOf({ id: 'format', state: 'done', pr: 'o/r#1', checked: 'ran it' }, { id: 'later', state: 'open', needs: ['page', 'format'] },
  { id: 'page', state: 'building', branch: 'feat/page' }, { id: 'export', state: 'checking', pr: 'o/r#2' },
  { id: 'text', state: 'decision', result: 'deliverables/text.md' }, { id: 'film', state: 'dropped' })
const merged = ref => ({ ok: true, data: gh(ref, { state: 'merged' }) })
const rowsOf = el => el.$$('.fo-row.is-part').map(r => [r.$('.fo-title').text(), r.$('.fo-state').text()])

test('parts: what waits for the person first, then being checked, being built, open; done ones folded, dropped only counted', async () => {
  const { c } = asking(ref => (ref === 'o/r#1' ? merged(ref) : { ok: true, data: gh(ref) }))
  const el = await show(page({ steps: '- [x] First\n- [ ] Second', parts: EVERY }), c)
  assert.deepEqual(rowsOf(el).slice(0, 4), [['What text delivers', en.part.decision], ['What export delivers', en.part.checking],
    ['What page delivers', en.part.building], ['What later delivers', en.part.open]])
  const fold = el.$('.fo-parts .fo-fold')
  assert.equal(fold.$('summary').text(), '1 done, 1 dropped')
  assert.deepEqual(rowsOf(fold), [['What format delivers', en.part.done]])
  assert.doesNotMatch(el.text(), /What film delivers/)
  assert.match(el.$('.fo-parts h3').text(), /^Parts 1 of 5$/)
  assert.equal(el.$('.fo-steps'), null, 'the parts stand where the steps stood')
})

test('under a part: its pull request as a link, else what it waits for, else its branch or its file', async () => {
  const { c } = asking(ref => ({ ok: true, data: gh(ref) }))
  const el = await show(page({ parts: EVERY }), c)
  const sub = what => el.$$('.fo-row.is-part').find(r => r.$('.fo-title').text() === `What ${what} delivers`).$('.fo-sub')
  assert.equal(sub('export').$('a').getAttribute('href'), 'https://github.com/o/r/pull/2')
  assert.match(sub('export').text(), /^o\/r#2/)
  assert.equal(sub('later').text(), en.waitsFor('What page delivers'), 'a part that is done keeps nobody waiting')
  assert.equal(sub('page').text(), 'feat/page')
  assert.equal(sub('text').text(), 'deliverables/text.md')
  const long = partsOf({ id: 'a', state: 'building', what: 'word '.repeat(27).trim() }, { id: 'b', state: 'open', needs: ['a'] })
  const cut = (await show(page({ parts: long }), c)).$$('.fo-sub').at(-1).text()
  assert.ok(cut.endsWith('…') && cut.length < 90, cut)
})

test('GitHub beats the list: merged and closed are said, and a done part that is not merged is not done', () => {
  const stand = (state, d) => { const st = logic.partStand({ id: 'a', state, pr: 'o/r#1' }, d); return [st.id, st.token, st.gh] }
  assert.deepEqual(stand('checking', gh('o/r#1', { state: 'merged' })), ['merged', 'success', true])
  assert.deepEqual(stand('decision', gh('o/r#1', { state: 'closed' })), ['closed', 'on-surface-muted', true])
  assert.deepEqual(stand('done', gh('o/r#1', { state: 'closed' })), ['closed', 'on-surface-muted', true])
  assert.deepEqual(stand('done', gh('o/r#1')), ['open', 'info', true])
  assert.deepEqual(stand('done', gh('o/r#1', { state: 'merged' })), ['done', 'success', false])
  assert.deepEqual(stand('building', gh('o/r#1')), ['building', 'info', false], 'both say the same')
  assert.deepEqual(stand('done', false), ['unknown', 'on-surface-muted', true])
  assert.deepEqual(stand('done', undefined), ['loading', 'on-surface-muted', true])
  assert.deepEqual(stand('decision', false), ['decision', 'warning', false], 'it waits for the person all the same')
  assert.notEqual(stand('done', gh('o/r#1', { state: 'merged', stale: 'budget' }))[1], 'success', 'an old answer is not shown green')
  assert.deepEqual(logic.partStand({ id: 'a', state: 'done', result: 'a.md' }), { id: 'done', token: 'success', gh: false })
})

test('a done part GitHub contradicts leaves the fold and the count', async () => {
  const parts = partsOf({ id: 'a', state: 'done', pr: 'o/r#1' }, { id: 'b', state: 'done', pr: 'o/r#2' }, { id: 'c', state: 'open' })
  const { c } = asking(ref => (ref === 'o/r#1' ? merged(ref) : { ok: true, data: gh(ref, { state: 'closed' }) }))
  const el = await show(page({ parts }), c)
  assert.match(el.$('.fo-parts h3').text(), /1 of 3$/)
  assert.equal(el.$('.fo-parts .fo-fold summary').text(), '1 done')
  assert.deepEqual(rowsOf(el).filter(([what]) => what === 'What b delivers'), [['What b delivers', en.stand.closed]])
})

test('no answer from GitHub: a part says so and is never green, its link stays', async () => {
  const { c } = asking(() => ({ ok: false, error: { message: 'no network' } }))
  const el = await show(page({ parts: partsOf({ id: 'a', state: 'done', pr: 'o/r#1' }, { id: 'b', state: 'checking', pr: 'o/r#2' }) }), c)
  assert.deepEqual(rowsOf(el), [['What b delivers', en.part.checking], ['What a delivers', en.stand.unknown]])
  assert.match(el.$$('.fo-sub')[0].text(), new RegExp(en.stand.unknown))
  assert.equal(el.$('.fo-parts .tk-success'), null)
  assert.equal(el.$$('.fo-sub a').length, 2)
})

test('at most six pull requests are asked in all, those of the parts first, and none stands twice', async () => {
  const four = partsOf(...[1, 2, 3, 4].map(n => ({ id: `p${n}`, state: 'checking', pr: `o/r#${n}` })))
  const { c, asked } = asking(ref => ({ ok: true, data: gh(ref) }))
  const el = await show(page({ parts: four, rows: [3, 4, 5, 6, 7, 8].map(n => pull(`O/r#${n}`)) }), c)
  assert.deepEqual(asked, ['o/r#1', 'o/r#2', 'o/r#3', 'o/r#4', 'O/r#5', 'O/r#6'])
  assert.deepEqual(el.$$('a.fo-title').map(n => n.text()), ['Title of O/r#5', 'Title of O/r#6'])
  assert.match(el.text(), new RegExp(en.moreRefs(2)))
  const eight = partsOf(...Array.from({ length: 8 }, (_, i) => ({ id: `p${i}`, state: 'done', pr: `o/r#${i + 1}` })))
  const many = asking(merged)
  const cut = await show(page({ parts: eight }), many.c)
  assert.equal(many.asked.length, 6)
  assert.equal(rowsOf(cut).filter(([, word]) => word === en.stand.unknown).length, 2, 'what was not asked is not called done')
})

test('nothing is asked before the task and its activity are both read: the six are chosen once', async () => {
  const { c, asked } = asking(ref => ({ ok: true, data: gh(ref) }))
  const s = page({ rows: [pull('o/r#7')], parts: EVERY })
  await show({ ...s, details: { ...s.details, task: { a: { status: 'loading', data: null } } } }, c)
  await show({ ...s, details: { ...s.details, task: {} } }, c)
  await show({ ...s, details: { ...s.details, activity: { 'task:a': { status: 'loading', data: null } } } }, c)
  assert.deepEqual(asked, [])
  await show({ ...s, details: { ...s.details, activity: { 'task:a': { status: 'error', error: 'gone' } } } }, c)
  assert.deepEqual(asked, ['o/r#2', 'o/r#1'], 'an activity that cannot be read holds nothing up')
})

test('waits for you: the open decisions and questions of the task, each a button to its item, above the parts', async () => {
  const c = recorder()
  const item = (id, over = {}) => ({ id, summary: `Summary of ${id}`, state: 'open', kind: 'decision', ...over })
  const inbox = [item('one'), item('two', { kind: 'question' }), item('three', { kind: 'result' }), item('four', { state: 'waiting' }), item('five', { state: 'approved' })]
  const el = await show(page({ parts: EVERY, inbox }), c)
  const labels = el.$$('.fo-part h3').map(n => n.text())
  assert.deepEqual(labels.slice(0, 3), ['Goal', `${en.waitsYou} 2`, 'Parts 0 of 5'])
  const buttons = el.$$('.fo-asks button')
  assert.deepEqual(buttons.map(b => b.text()), ['Summary of one', 'Summary of two'])
  buttons[1].click()
  assert.deepEqual(c.calls.filter(([name]) => name === 'openItem'), [['openItem', 'inbox:two']])
  assert.equal((await show(page({ parts: EVERY }), c)).$('.fo-asks'), null, 'nothing waits: no heading')
  assert.equal((await show(page({ steps: '- [ ] First', inbox }), c)).$('.fo-asks'), null, 'a task without parts looks as before')
})

test('a list of parts that does not hold is one sentence, the rest of the block stays', async () => {
  const { c } = asking(() => null)
  const parts = { list: [], done: 0, total: 0, can_start: [], waits_for_you: [], problem: 'b: needs a first, checked' }
  const el = await show(page({ steps: '- [x] First', parts }), c)
  assert.match(el.$('.fo-parts').text(), /b: needs a first, checked/)
  assert.equal(el.$('.fo-parts .fo-n'), null, 'no count of a list nobody can read')
  assert.match(el.text(), /A goal in one sentence\./)
  const line = (await show(page({ parts }), c, { ...x, kind: 'tab', group: 'asks' })).$('.fo-toggle')
  assert.match(line.text(), new RegExp(en.partsUnread))
})

test('on a point that asks the one line counts the parts, not the steps, and asks GitHub nothing', async () => {
  const { c, asked } = asking(merged)
  const el = await show(page({ steps: '- [x] First\n- [x] Second', parts: EVERY }), c, { ...x, kind: 'tab', group: 'asks' })
  assert.equal(el.$('.fo-toggle .fo-n').text(), 'Parts 1 of 5')
  assert.deepEqual([el.$$('.fo-part').length, asked.length], [0, 0])
})

test('both languages word every state of a part', () => {
  for (const lang of ['en', 'de']) {
    const o = text.TABLES[lang].flow.outcome
    for (const id of ['open', 'building', 'checking', 'decision', 'done']) assert.ok(o.part[id], `${lang} ${id}`)
    for (const say of [o.parts, o.waitsYou, o.partsUnread, o.waitsFor('x'), o.partsBroken('x'), o.partsOver(1, 0), o.partsOver(0, 1), o.partsOver(2, 1), o.partsOver(0, 0, 1), o.partsUnsure(1)]) assert.ok(say, lang)
  }
  assert.notEqual(text.TABLES.de.flow.outcome.waitsYou, en.waitsYou)
  assert.deepEqual([1, 2].map(n => text.TABLES.de.flow.outcome.partsOver(0, 0, n)), ['1 wird noch gefragt', '2 werden noch gefragt'])
})

test('the demo has one task with every state of a part once, its question to the person in the inbox, in both languages', async () => {
  const said = {}
  for (const lang of ['en', 'de']) {
    const tr = mock.createMockTransport({ lang, latency: 0 })
    const { data } = await tr.get('/api/task?slug=demo-task')
    said[lang] = data.parts.list.map(p => p.what)
    assert.deepEqual(data.parts.list.map(p => p.state).sort(), ['building', 'checking', 'decision', 'done', 'dropped', 'open'])
    assert.deepEqual([data.parts.done, data.parts.total], [1, 5])
    assert.equal(logic.partsAsk(data).length, 1)
    const answers = {}
    for (const { ref } of logic.partPulls(data.parts)) answers[ref] = (await tr.get(`/api/github?ref=${encodeURIComponent(ref)}`)).data
    const g = logic.partsGlance(data.parts, answers)
    assert.deepEqual([g.rows.map(p => p.state), g.over.length, g.dropped, g.done], [['decision', 'checking', 'building', 'open'], 1, 1, 1])
    assert.equal((await tr.get('/api/task?slug=docs-refresh')).data.parts, null)
  }
  assert.ok(said.en.every((what, i) => what !== said.de[i]), 'the demo speaks both')
})

test('the count holds only what is confirmed: merged, or done without a pull request; the rest is said in one line', async () => {
  const parts = partsOf({ id: 'a', state: 'done', pr: 'o/r#1' }, { id: 'b', state: 'done', pr: 'o/r#2' }, { id: 'c', state: 'done', result: 'c.md' }, { id: 'd', state: 'open' })
  const none = await show(page({ parts }), asking(() => ({ ok: false })).c)
  assert.equal(none.$('.fo-parts h3').text(), 'Parts 1 of 4')
  assert.match(none.text(), new RegExp(en.partsUnsure(2)))
  assert.equal(rowsOf(none).filter(([, w]) => w === en.stand.unknown).length, 2)
  const all = await show(page({ parts }), asking(merged).c)
  assert.equal(all.$('.fo-parts h3').text(), 'Parts 3 of 4')
  assert.doesNotMatch(all.text(), /done by the list/)
})

test('while GitHub is asked a done part is neither done nor a failure', async () => {
  const parts = partsOf({ id: 'a', state: 'done', pr: 'o/r#1' }, { id: 'c', state: 'done', result: 'c.md' })
  const c = new Proxy(recorder(), { get: (o, p) => (p === 'github' ? () => new Promise(() => {}) : o[p]) })
  const el = await show(page({ parts }), c)
  assert.equal(el.$('.fo-parts h3').text(), 'Parts 1 of 2')
  assert.equal(el.$('.fo-parts .fo-fold summary').text(), en.partsOver(1, 0, 1))
  assert.match(el.text(), new RegExp(en.asking))
  assert.doesNotMatch(el.text(), new RegExp(`${en.stand.unknown}|not confirmed`))
})

test('six requests for as long as the task is open: a change of the list asks no more and throws no answer away', async () => {
  const list = Array.from({ length: 30 }, (_, i) => ({ id: `p${i}`, state: 'done', pr: `o/r#${i + 1}` }))
  const { c, asked } = asking(merged)
  const at = state => html`<${Outcome} x=${x} s=${page({ parts: partsOf(...list.map((p, i) => (i >= 20 && i < 23 ? { ...p, state } : p))) })} c=${c} />`
  const el = mount(at('done'))
  for (let i = 0; i < 30; i++) await settle()
  assert.equal(asked.length, 6)
  assert.equal(el.$('.fo-parts h3').text(), 'Parts 6 of 30')
  redraw(el, at('checking'))
  for (let i = 0; i < 30; i++) await settle()
  assert.equal(asked.length, 6, 'no more')
  assert.equal(el.$('.fo-parts h3').text(), 'Parts 6 of 30', 'the six answers stand')
})

test('a list that changes while a request is on its way keeps its answer, and an answered result stays', async () => {
  const waiting = []
  const c = new Proxy(recorder(), { get: (o, p) => (p === 'github' ? ref => new Promise(res => waiting.push({ ref, go: () => res(merged(ref)) })) : o[p]) })
  const rows = [2, 3, 4, 5, 6].map(n => pull(`o/r#${n}`))
  const at = (...more) => html`<${Outcome} x=${x} s=${page({ rows, parts: partsOf({ id: 'a', state: 'done', pr: 'o/r#1' }, ...more) })} c=${c} />`
  const el = mount(at())
  await settle()
  redraw(el, at({ id: 'b', state: 'checking', pr: 'o/r#9' }))
  await settle()
  for (let i = 0; i < 30; i++) { waiting.at(-1).go(); await settle() }
  assert.deepEqual(waiting.map(w => w.ref), [1, 2, 3, 4, 5, 6].map(n => `o/r#${n}`))
  assert.equal(el.$$('a.fo-title').length, 5)
})

test('one pull request in two spellings is one request, at the parts and under Results', async () => {
  const { c, asked } = asking(merged)
  const parts = partsOf({ id: 'a', state: 'done', pr: 'Acme/Open#71' }, { id: 'b', state: 'done', pr: 'acme/open#71' })
  const el = await show(page({ parts, rows: [pull('o/r#1'), pull('O/R#1')] }), c)
  assert.deepEqual(asked, ['Acme/Open#71', 'o/r#1'])
  assert.equal(el.$('.fo-parts h3').text(), 'Parts 2 of 2')
  assert.equal(el.$$('a.fo-title').length, 1)
})
