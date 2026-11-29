// SPDX-License-Identifier: MIT
// The Apply control on the triage strip (scripts/web/triage.js): a first click only shows the dry run of
// `triage.py apply` (what would change per item, with the reason), a second confirm applies; the policy is the
// config's (work.review.apply), never the page's, and with none the control says so and changes nothing.
import test from 'node:test'
import assert from 'node:assert/strict'
import { loadCockpit, mount, recorder, settle } from './cockpit_render.mjs'

const { html, text, logic, triage } = await loadCockpit()

const PREVIEW = {
  policy: { inbox: ['close'], task: ['close'] }, at: '2026-11-29T09:00:00', dry_run: true,
  steps: [
    { key: 'task:alpha', action: 'close', what: 'task close alpha', why: 'PR merged on 08.10.', done: false },
    { key: 'inbox:x-1', action: 'close', why: 'a question', skipped: 'gate only-you: the person\'s', done: false },
  ],
  proposals: [{ key: 'ref:org/app#4', action: 'propose', what: 'propose closing org/app#4', why: 'closed by PR 9', done: false }],
}
const NONE = { policy: {}, at: '2026-11-29T09:00:00', dry_run: true, steps: [], proposals: [] }

function state(apply = null) {
  return { triage: { items: { 'task:alpha': { title: 'Alpha work' } }, last: { at: '2026-11-29T09:00:00', cost_ct: 1 } },
    triageApply: apply, ui: { busy: {}, triageFilter: 'all' }, work: {} }
}

const bar = (s, c) => mount(html`<${triage.TriageBar} s=${s} c=${c} items=${[]} byKey=${new Map()} />`)
const button = (root, label) => root.$$('button').find(b => b.textContent.trim().startsWith(label))

test('the first click on Apply only asks for the dry run', async () => {
  const t = text.TABLES.en.triage
  const c = recorder()
  const root = bar(state(), c)
  button(root, t.apply).click()
  await settle()
  assert.deepEqual(c.calls.filter(x => x[0] === 'triageApply'), [['triageApply', true]])
})

test('the dry run lists what would change per item with its reason, and a second confirm applies', async () => {
  const t = text.TABLES.en.triage
  const c = recorder()
  const root = bar(state({ stage: 'preview', result: PREVIEW }), c)
  const said = root.textContent
  assert.match(said, /task close alpha/)
  assert.match(said, /PR merged on 08\.10\./)
  assert.match(said, /Alpha work/)                       // the item's title where the triage knows it
  assert.match(said, /propose closing org\/app#4/)
  assert.match(said, /gate only-you/)                     // what stays as it is says why
  button(root, t.applyConfirm(2)).click()
  await settle()
  assert.deepEqual(c.calls.filter(x => x[0] === 'triageApply'), [['triageApply', false]])
  button(root, t.applyCancel).click()
  assert.ok(c.calls.some(x => x[0] === 'triageApplyClose'))
})

test('with an empty policy the control says so and offers nothing to apply', () => {
  const t = text.TABLES.en.triage
  const root = bar(state({ stage: 'preview', result: NONE }), recorder())
  assert.ok(root.textContent.includes(t.applyNone))
  assert.equal(button(root, t.applyConfirm(0)), undefined)
})

test('after applying it says how many changed', () => {
  const t = text.TABLES.en.triage
  const done = { ...PREVIEW, dry_run: false, steps: [{ ...PREVIEW.steps[0], done: true }, PREVIEW.steps[1]], proposals: [] }
  const root = bar(state({ stage: 'done', result: done }), recorder())
  assert.ok(root.textContent.includes(t.applyDone(1)))
})

test('applyChanges counts what would change, never what is left alone', () => {
  assert.equal(logic.applyChanges(PREVIEW), 2)
  assert.equal(logic.applyChanges(NONE), 0)
  assert.equal(logic.applyChanges(null), 0)
})

test('the loader posts dry_run and keeps the answer; a failure leaves a note', async () => {
  let s = { triageApply: null, ui: { busy: {} }, notes: [] }
  const posts = []
  const answers = { ok: true, status: 200, data: { ok: true, apply: PREVIEW } }
  const set = f => { s = f(s) }
  const withBusy = logic.createWithBusy(() => s.ui.busy, f => set(x => ({ ...x, ui: { ...x.ui, busy: f(x.ui.busy) } })))
  const fail = res => set(x => ({ ...x, notes: [...x.notes, res] }))
  const loaders = logic.createLoaders({ api: { post: async (p, b) => { posts.push([p, b]); return answers } }, set, fail, withBusy })
  await loaders.triageApply(true)
  assert.deepEqual(posts, [['/api/triage/apply', { dry_run: true }]])
  assert.deepEqual(s.triageApply, { stage: 'preview', result: PREVIEW })
  await loaders.triageApply(false)
  assert.deepEqual(posts[1], ['/api/triage/apply', { dry_run: false }])
  assert.equal(s.triageApply.stage, 'done')
  loaders.triageApplyClose()
  assert.equal(s.triageApply, null)
  answers.ok = false
  answers.error = { code: 'apply_failed', message: 'x' }
  await loaders.triageApply(true)
  assert.equal(s.notes.length, 1)
})

test('both languages word the control', () => {
  for (const lang of ['en', 'de']) {
    const t = text.TABLES[lang].triage
    for (const k of ['apply', 'applyTitle', 'applyNone', 'applyNothing', 'applyCancel', 'applyClose', 'applyLeft'])
      assert.equal(typeof t[k], 'string', `${lang} ${k}`)
    for (const k of ['applyConfirm', 'applyDone', 'applyWould']) assert.equal(typeof t[k](2), 'string', `${lang} ${k}`)
    assert.doesNotMatch(JSON.stringify(Object.fromEntries(Object.entries(t).filter(([k]) => k.startsWith('apply'))
      .map(([k, v]) => [k, typeof v === 'function' ? v(2) : v]))), /[–—]/)
  }
})
