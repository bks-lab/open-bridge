// SPDX-License-Identifier: MIT
// Tests of the block Goal, Steps, Results between the card of a task and its tabs (scripts/web/views/outcome.js, its
// rules in flow.js), no npm dependencies.
//
//   node --test scripts/tests/bridge_cockpit_outcome.test.mjs
//
// It says at a glance what the task is for, where it stands and what came out of it. A state GitHub did not give is
// said to be unknown, never green.
import test from 'node:test'
import assert from 'node:assert/strict'
import { cockpitState, loadCockpit, mount, recorder, settle } from './cockpit_render.mjs'

const { html, views, text, logic } = await loadCockpit()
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
const page = ({ steps = '', rows = [], goal = 'A goal in one sentence.' } = {}) => cockpitState(NOW, { now: NOW, ui: { busy: {} },
  details: { inbox: {}, task: { a: { status: 'ok', data: { card: { goal }, sections: [{ heading: 'Next', text: steps }] } } },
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
