// SPDX-License-Identifier: MIT
// The cockpit, a task at a glance: Goal, Steps and Results between its card and its tabs in the one point view
// (views/flowpoint.js). The goal of its card, its checklist short (the last done step, the next, a few after it) and
// what came out of it: the pull requests its activity and its STATUS.md name, each with where it stands, and the
// newest files in its deliverables. It loads nothing the tabs do not load (views/flowtabs.js reads the task and its activity), except the
// state of at most six references, one after the other through /api/github (kept ten minutes on the server). An issue
// is no result and stays under Activity. A part without content stays out, and so does the block. On a point that asks
// it is one line, its goal, until it is opened: the question and the tabs keep their place in view.
// The rules are logic.js hasOutcome, stepsGlance, outcomesOf and pullStand.

import { html, useEffect, useState } from '../vendor/htm-preact-3.1.1.module.js'
import { activityWhen, hasOutcome, outcomesOf, pullStand, stepsGlance, stepsOf } from '../logic.js'
import { T, language } from '../text.js'
import { Icon, StateLine } from './parts.js'

const NONE = []

/** What GitHub says about each reference: {ref: data}, false where it did not answer, nothing while it is asked */
function useStands(refs, c) {
  const [said, setSaid] = useState({})
  const names = refs.map(r => r.ref).join(' ')
  useEffect(() => {
    let live = true
    const ask = async () => {
      for (const ref of names.split(' ').filter(r => r && !(r in said))) {
        let res = null
        try { res = await c.github?.(ref) } catch { /* unknown, like no answer */ }
        if (!live) return
        setSaid(x => ({ ...x, [ref]: res?.ok && res.data?.type ? res.data : false }))
      }
    }
    ask()
    return () => { live = false }
  }, [names])
  return said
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
  const pulls = o.refs.filter(r => (said[r.ref] ? said[r.ref].type === 'pr' : r.pull))
    .sort((a, b) => pullStand(said[a.ref]).rank - pullStand(said[b.ref]).rank)
  const asking = o.refs.some(r => said[r.ref] === undefined)
  const more = o.more + o.refs.filter(r => said[r.ref] === false && !r.pull).length
  const n = pulls.length + o.docs.length + o.moreDocs
  if (!n && !asking && !more) return null
  const given = pulls.map(r => said[r.ref]).filter(d => d?.fetched_at)
  const oldest = given.map(d => Date.parse(d.fetched_at)).filter(Number.isFinite).sort((a, b) => a - b)[0]
  const at = oldest ? new Intl.DateTimeFormat(language(), { hour: '2-digit', minute: '2-digit' }).format(new Date(oldest)) : null
  return html`<div class="fo-part"><h3 class="label-caps">${f.results} ${n ? html`<span class="fo-n">${n}</span>` : null}</h3>
    <ul class="fo-list">
      ${pulls.map(r => html`<${Pull} key=${r.ref} r=${r} d=${said[r.ref]} />`)}
      ${o.docs.map(d => html`<${File} key=${d.path} d=${d} c=${c} />`)}
    </ul>
    ${o.moreDocs ? html`<button type="button" class="btn-link fo-more" onClick=${() => { c.flowTab('activity'); c.flowFilter('docs') }}>${f.moreDocs(o.moreDocs)}</button>` : null}
    ${more ? html`<p class="muted small fo-foot">${f.moreRefs(more)}</p>` : null}
    ${asking || at ? html`<p class="muted small fo-foot">${asking ? f.asking : given.some(d => d.stale) ? f.stale(at) : f.asOf(at)}</p>` : null}
  </div>`
}

/** Goal, Steps and Results of the task `x` stands for; nothing for any other point */
export function Outcome({ x, s, c }) {
  const on = hasOutcome(x)
  const row = on ? x.row : null
  // a closed copy is read by its folder (the point's `file`), any other task by its slug, as the tabs read it
  const detail = on ? s.details?.task?.[x.file ?? row.task]?.data ?? null : null
  const o = outcomesOf(on ? s.details?.activity?.[row.key]?.data : null, detail)
  // a point that asks: its question and the tabs come first, so the block is one line until it is opened
  const asks = on && x.group === 'asks'
  const [open, setOpen] = useState(false)
  const folded = asks && !open
  const said = useStands(folded ? NONE : o.refs, c)
  if (!on) return null
  const f = T().flow.outcome
  const goal = (detail?.card ?? row.card)?.goal ?? null
  const g = stepsGlance(stepsOf(detail))
  const some = o.refs.length || o.docs.length || o.more
  const results = some && !folded ? Results({ o, said, c }) : null
  if (!goal && !g && !(folded ? some : results)) return null
  return html`<section class=${`fo${folded ? ' is-folded' : ''}`} aria-label=${f.label}>
    ${asks ? html`<button type="button" class="fo-toggle" aria-expanded=${String(open)} onClick=${() => setOpen(!open)}>
      <span class=${folded && goal ? 'fo-goal' : null}>${folded && goal ? goal : f.label}</span>${g ? html`<span class="fo-n">${f.steps} ${f.stepsOf(g.done, g.total)}</span>` : null}</button>` : null}
    ${folded ? null : html`
    ${goal ? html`<div class="fo-part"><h3 class="label-caps">${f.goal}</h3><p class="fo-goal">${goal}</p></div>` : null}
    ${g ? html`<${Steps} g=${g} c=${c} />` : null}
    ${results}`}
  </section>`
}
