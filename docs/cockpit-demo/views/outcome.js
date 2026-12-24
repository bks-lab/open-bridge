// SPDX-License-Identifier: MIT
// The cockpit, a task at a glance: Goal, Steps and Results between its card and its tabs in the one point view
// (views/flowpoint.js). The goal of its card, its checklist short (the last done step, the next, a few after it) and
// what came out of it: the pull requests its activity and its STATUS.md name, each with where it stands, and the
// newest files in its deliverables. It loads nothing the tabs do not load (views/flowtabs.js reads the task and its activity), except the
// state of at most six references, one after the other through /api/github (kept ten minutes on the server). An issue
// is no result and stays under Activity. A part without content stays out, and so does the block. On a point that asks
// it is one line, its goal, until it is opened: the question and the tabs keep their place in view.
// A task that several agents build (the parts: of its STATUS.md, lib/parts.py) shows its Parts instead of its Steps:
// each with where it stands, and above them what waits for the person. GitHub beats the list there too.
// The rules are logic.js hasOutcome, stepsGlance, outcomesOf, pullStand, partsGlance and partsAsk.

import { html, useEffect, useRef, useState } from '../vendor/htm-preact-3.1.1.module.js'
import { activityWhen, askedKeys, hasOutcome, outcomesOf, partPulls, partsAsk, partsGlance, pullStand, refKey, short, stepsGlance, stepsOf } from '../logic.js'
import { T, language } from '../text.js'
import { Icon, StateLine } from './parts.js'

const NONE = []
const WAITS_MAX = 60

/** Whether a detail is still on its way: nothing read yet, and no error either */
const coming = entry => !entry || (entry.status === 'loading' && !entry.data)

/** What GitHub says about each reference, by refKey: {key: data}, false where it did not answer, nothing while it is
 *  asked. At most six for as long as the task is open, whatever its list becomes meanwhile: `had` holds their keys, and
 *  what one answered stays */
function useStands(c) {
  const [said, setSaid] = useState({})
  const at = useRef({ had: new Set(), queue: [], busy: false, live: true }).current
  useEffect(() => { at.live = true; return () => { at.live = false } }, [])
  const ask = async refs => {
    const keys = askedKeys(refs, at.had)
    for (const { ref } of refs) if (keys.has(refKey(ref)) && !at.had.has(refKey(ref))) { at.had.add(refKey(ref)); at.queue.push(ref) }
    if (at.busy) return
    at.busy = true
    while (at.live && at.queue.length) {
      const ref = at.queue.shift()
      let res = null
      try { res = await c.github?.(ref) } catch { /* unknown, like no answer */ }
      if (at.live) setSaid(x => ({ ...x, [refKey(ref)]: res?.ok && res.data?.type ? res.data : false }))
    }
    at.busy = false
  }
  return { said, had: at.had, ask }
}

function Step({ st, next = false }) {
  const f = T().flow
  return html`<li class=${`fo-step${st.done ? ' is-done' : next ? ' is-next' : ''}`}>
    <span class="fo-mark" aria-hidden="true">${st.done ? '✓' : ''}</span>
    <span><span class="sr-only">${st.done ? f.steps.done : f.steps.todo}: </span>${st.text}${next ? html` <span class="fo-tag">${f.outcome.next}</span>` : null}</span></li>`
}

function Steps({ g, c }) {
  const f = T().flow.outcome
  return html`<div class="fo-part"><h3 class="label-caps">${f.steps} <span class="fo-n">${f.stepsOf(g.done, g.total)}</span></h3>
    ${g.before.length ? html`<details class="fo-fold"><summary>${f.before(g.before.length)}</summary>
      <ul class="fo-steps">${g.before.map((st, k) => html`<${Step} key=${k} st=${st} />`)}</ul></details>` : null}
    <ul class="fo-steps">
      ${g.last ? html`<${Step} st=${g.last} />` : null}
      ${g.next ? html`<${Step} st=${g.next} next />` : null}
      ${g.rest.map((st, k) => html`<${Step} key=${k} st=${st} />`)}
    </ul>
    ${g.more ? html`<button type="button" class="btn-link fo-more" onClick=${() => c.flowTab('steps')}>${f.moreSteps(g.more)}</button>` : null}
  </div>`
}

/** What waits for the person: the open questions of this task in the inbox, each a way to its item */
function Asks({ asks, c }) {
  return html`<div class="fo-part fo-asks"><h3 class="label-caps">${T().flow.outcome.waitsYou} <span class="fo-n">${asks.length}</span></h3>
    <ul class="fo-list">${asks.map(i => html`<li key=${i.id} class="fo-row is-part">
      <button type="button" class="btn-link fo-title" onClick=${() => c.openItem(`inbox:${i.id}`)}>${i.summary || i.id}</button></li>`)}</ul></div>`
}

/** One part: what it delivers, where it stands, and small its pull request, what it waits for, its branch or its file */
function Part({ p }) {
  const f = T().flow.outcome
  const github = p.stand.gh || !p.pr ? null : f.stand[p.d === undefined ? 'loading' : pullStand(p.d).id]
  const sub = p.pr ? html`<a class="mono" href=${p.url} target="_blank" rel="noopener noreferrer">${p.pr}</a>${github ? ` ${github}` : null}`
    : p.waits.length ? f.waitsFor(p.waits.map(n => short(n.what, WAITS_MAX)).join(', '))
      : p.branch || p.result ? html`<span class="mono">${p.branch || p.result}</span>` : null
  return html`<li class="fo-row is-part"><span class="fo-main"><span class="fo-title">${p.what}</span>
      ${sub ? html`<span class="fo-sub muted small">${sub}</span>` : null}</span>
    <span class="fo-state"><${StateLine} token=${p.stand.token} word=${(p.stand.gh ? f.stand : f.part)[p.stand.id]} /></span></li>`
}

function Parts({ g }) {
  const f = T().flow.outcome
  if (g.problem) return html`<div class="fo-part fo-parts"><h3 class="label-caps">${f.parts}</h3><p class="fo-broken">${f.partsBroken(g.problem)}</p></div>`
  const list = parts => html`<ul class="fo-list">${parts.map(p => html`<${Part} key=${p.id} p=${p} />`)}</ul>`
  const over = f.partsOver(g.over.length - g.asking, g.dropped, g.asking)
  return html`<div class="fo-part fo-parts"><h3 class="label-caps">${f.parts} <span class="fo-n">${f.stepsOf(g.done, g.total)}</span></h3>
    ${g.rows.length ? list(g.rows) : null}
    ${g.over.length ? html`<details class="fo-fold"><summary>${over}</summary>${list(g.over)}</details>`
      : over ? html`<p class="muted small fo-foot">${over}</p>` : null}
    ${g.unsure ? html`<p class="muted small fo-foot">${f.partsUnsure(g.unsure)}</p>` : null}
    <${AsOf} ds=${[...g.rows, ...g.over].filter(p => p.pr).map(p => p.d)} />
  </div>`
}

/** How old what GitHub said is: `ds` its answers, undefined while one is asked, false without one */
function AsOf({ ds }) {
  const f = T().flow.outcome
  const given = ds.filter(d => d?.fetched_at)
  const asking = ds.some(d => d === undefined)
  const oldest = given.map(d => Date.parse(d.fetched_at)).filter(Number.isFinite).sort((a, b) => a - b)[0]
  const at = oldest ? new Intl.DateTimeFormat(language(), { hour: '2-digit', minute: '2-digit' }).format(new Date(oldest)) : null
  return asking || at ? html`<p class="muted small fo-foot">${asking ? f.asking : given.some(d => d.stale) ? f.stale(at) : f.asOf(at)}</p>` : null
}

/** One pull request: its title to GitHub, its ref and checks, where it stands (`d` undefined while it is asked) */
function Pull({ r, d }) {
  const t = T()
  const f = t.flow.outcome
  const stand = d === undefined ? { id: 'loading', token: 'on-surface-muted' } : pullStand(d)
  const ch = d?.state === 'open' ? d.pr?.checks : null
  return html`<li class="fo-row"><span class="fo-ic"><${Icon} name="pull" /></span>
    <span class="fo-main"><a class="fo-title" href=${d?.url ?? r.href} target="_blank" rel="noopener noreferrer">${d?.title ?? r.title ?? r.ref}</a>
      <span class="fo-sub muted small"><span class="mono">${r.ref}</span>
        ${ch?.state ? t.gh.checksState(ch.state, ch.total, ch.failing?.length ?? 0, ch.running?.length ?? 0) : null}</span></span>
    <span class="fo-state"><${StateLine} token=${stand.token} word=${f.stand[stand.id]} /></span></li>`
}

function File({ d, c }) {
  const f = T().flow.outcome
  const name = d.path.split('/').pop()
  return html`<li class="fo-row"><span class="fo-ic"><${Icon} name="file" /></span>
    <span class="fo-main">${d.link ? html`<a class="fo-title" href=${c.docHref(d.link.slug, d.link.path)} target="_blank" rel="noopener noreferrer">${name}</a>`
      : html`<span class="fo-title">${name}</span>`}
      <span class="fo-sub muted small">${activityWhen(d.at, language())}</span></span>
    <span class="fo-state muted">${f.file}</span></li>`
}

function Results({ o, said, c }) {
  const f = T().flow.outcome
  // only GitHub tells an issue from a pull request behind a short reference: without its answer such a one stays out
  // and is counted as not checked
  const of = r => said[refKey(r.ref)]
  const pulls = o.refs.filter(r => (of(r) ? of(r).type === 'pr' : r.pull)).sort((a, b) => pullStand(of(a)).rank - pullStand(of(b)).rank)
  const asking = o.refs.some(r => of(r) === undefined)
  const more = o.more + o.refs.filter(r => of(r) === false && !r.pull).length
  const n = pulls.length + o.docs.length + o.moreDocs
  if (!n && !asking && !more) return null
  return html`<div class="fo-part"><h3 class="label-caps">${f.results} ${n ? html`<span class="fo-n">${n}</span>` : null}</h3>
    <ul class="fo-list">
      ${pulls.map(r => html`<${Pull} key=${r.ref} r=${r} d=${of(r)} />`)}
      ${o.docs.map(d => html`<${File} key=${d.path} d=${d} c=${c} />`)}
    </ul>
    ${o.moreDocs ? html`<button type="button" class="btn-link fo-more" onClick=${() => { c.flowTab('activity'); c.flowFilter('docs') }}>${f.moreDocs(o.moreDocs)}</button>` : null}
    ${more ? html`<p class="muted small fo-foot">${f.moreRefs(more)}</p>` : null}
    <${AsOf} ds=${asking ? [undefined] : pulls.map(of)} />
  </div>`
}

/** Goal, Steps (or Parts) and Results of the task `x` stands for; nothing for any other point */
export function Outcome({ x, s, c }) {
  const on = hasOutcome(x)
  const row = on ? x.row : null
  // a closed copy is read by its folder (the point's `file`), any other task by its slug, as the tabs read it
  const file = on ? s.details?.task?.[x.file ?? row.task] : null
  const feed = on ? s.details?.activity?.[row.key] : null
  const detail = file?.data ?? null
  const { said, had, ask } = useStands(c)
  const o = outcomesOf(feed?.data, detail, had)
  // a point that asks: its question and the tabs come first, so the block is one line until it is opened
  const asks = on && x.group === 'asks'
  const [open, setOpen] = useState(false)
  const folded = asks && !open
  // chosen once both are read, the parts first: else a late answer would add to the six
  const refs = [...partPulls(detail?.parts), ...o.refs]
  const ready = !folded && !coming(file) && !coming(feed)
  useEffect(() => { if (ready) ask(refs) }, [ready, refs.map(r => r.ref).join(' ')])
  if (!on) return null
  const f = T().flow.outcome
  const goal = (detail?.card ?? row.card)?.goal ?? null
  const parts = partsGlance(detail?.parts, said, askedKeys(refs, had))
  const g = parts ? null : stepsGlance(stepsOf(detail))
  const asked = parts ? partsAsk(detail) : NONE
  // folded, GitHub is not asked: the list's own count
  const done = parts ? parts.done + (folded ? parts.asking + parts.unsure : 0) : 0
  const count = parts?.problem ? f.partsUnread : parts ? `${f.parts} ${f.stepsOf(done, parts.total)}` : g ? `${f.steps} ${f.stepsOf(g.done, g.total)}` : null
  const some = o.refs.length || o.docs.length || o.more
  const results = some && !folded ? Results({ o, said, c }) : null
  if (!goal && !g && !parts && !(folded ? some : results)) return null
  return html`<section class=${`fo${folded ? ' is-folded' : ''}`} aria-label=${f.label}>
    ${asks ? html`<button type="button" class="fo-toggle" aria-expanded=${String(open)} onClick=${() => setOpen(!open)}>
      <span class=${folded && goal ? 'fo-goal' : null}>${folded && goal ? goal : f.label}</span>${count ? html`<span class="fo-n">${count}</span>` : null}</button>` : null}
    ${folded ? null : html`
    ${goal ? html`<div class="fo-part"><h3 class="label-caps">${f.goal}</h3><p class="fo-goal">${goal}</p></div>` : null}
    ${asked.length ? html`<${Asks} asks=${asked} c=${c} />` : null}
    ${parts ? html`<${Parts} g=${parts} />` : g ? html`<${Steps} g=${g} c=${c} />` : null}
    ${results}`}
  </section>`
}
