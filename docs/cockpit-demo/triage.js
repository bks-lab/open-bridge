// SPDX-License-Identifier: MIT
// Triage on the task and inbox pages: one glance per row says what it is about (gist), whether it can
// go (closable), and who does it (the AI, with its effort as dots, or you, with why). On top of the
// page a strip filters by that, counts each choice, closes everything closable in two clicks and sorts
// again on a click (scripts/triage.py, cached per item, so a run costs cents). The dashboard's own
// pieces stay in views/; this file only draws what the triage adds, from s.triage.

import { html, useEffect } from './vendor/htm-preact-3.1.1.module.js'
import { TRIAGE_APPLY_BUSY, TRIAGE_FILTERS, actionRow, applyChanges, bucketCounts, bucketDefs, centsText, checkPick, checkPickText, effortDots, flowBucketsOn, startMode, triageCounts, triageKey,
  triageRunning } from './logic.js'
import { T, language } from './text.js'
import { SettleMenu } from './views/day.js'
import { useRoving } from './views/parts.js'

const TONE = { close: 'success', ai: 'info', you: 'warning', either: 'on-surface-muted', unclear: 'on-surface-muted' }

/** What a row is about, in one line, and the three marks: can go, the AI can do it, it needs you */
export function TriageGist({ tri, keyRow, c, s }) {
  const t = T()
  if (!tri) return null
  const dots = effortDots(tri.effort)
  const busy = keyRow && !!s.ui.busy[keyRow.key]
  // the model the check implies for an item the AI may do, while Auto is on (logic.js checkPick)
  const pick = checkPick(tri, s.launch)
  // with the briefing's buckets on the row's bucket bar says who does it and offers the answers: the gist stays,
  // the triage's own words (can go, the AI can do it, needs you) do not stand beside the bucket's
  if (flowBucketsOn(s)) return html`<div class="tri"><span class="tri-gist">${tri.gist}</span></div>`
  return html`<div class="tri">
    <span class="tri-gist">${tri.gist}</span>
    <span class="tri-marks">
      ${tri.verdict === 'close' ? html`<span class="tri-mark tri-close" title=${tri.reason || undefined}>${t.triage.close}</span>` : null}
      ${tri.verdict === 'unclear' ? html`<span class="tri-mark tri-unclear" title=${tri.reason || undefined}>${t.triage.unclear}</span>` : null}
      ${tri.doer === 'ai' || tri.doer === 'either' ? html`<span class=${`tri-mark tri-${tri.doer}`} title=${tri.why || undefined}>
        ${tri.doer === 'ai' ? t.triage.ai : t.triage.either}
        ${dots ? html`<span class="tri-dots" role="img" aria-label=${t.triage.effort[tri.effort]}>${[1, 2, 3].map(i => html`<i key=${i} class=${i <= dots ? 'on' : ''}></i>`)}</span>` : null}</span>` : null}
      ${pick ? html`<span class="tri-mark tri-model" title=${t.launch.checkPickTitle}>${checkPickText(pick, t)}</span>` : null}
      ${tri.doer === 'you' ? html`<span class="tri-mark tri-you" title=${tri.why || undefined}>${tri.why ? `${t.triage.you}: ${tri.why}` : t.triage.you}</span>` : null}
      ${tri.doer === 'ai' && keyRow && startMode(keyRow) === 'do' ? html`<button type="button" class="btn btn-secondary btn-xs tri-do" disabled=${busy}
        title=${t.triage.doTitle} onClick=${() => c.act('do_it', { keys: [keyRow.key] })}><span class="btn-label">${t.triage.doIt}</span></button>` : null}
    </span>
  </div>`
}

/** What `triage.py apply` did or would do, one line per item: what, why, or why it stays as it is. A dry run
 *  offers the second confirm; with no policy (work.review.apply unset) it says so and offers nothing */
export function TriageApply({ s, c }) {
  const t = T().triage
  const ap = s.triageApply
  if (!ap?.result) return null
  const r = ap.result
  const items = s.triage?.items ?? {}
  const steps = [...(r.steps ?? []), ...(r.proposals ?? [])]
  const n = applyChanges(r)
  const none = !Object.keys(r.policy ?? {}).length
  const busy = !!s.ui?.busy?.[TRIAGE_APPLY_BUSY]
  const head = none ? t.applyNone : ap.stage === 'done' ? t.applyDone(steps.filter(x => x.done).length)
    : n ? t.applyWould(n) : t.applyNothing
  return html`<div class="tri-apply" role="region" aria-label=${t.apply}>
    <p class="small">${head}</p>
    ${steps.length && !none ? html`<ul class="tri-apply-list">${steps.map(x => html`<li key=${x.key}>
      <span class="tri-gist">${items[x.key]?.title || x.key}</span>
      <span class="small">${x.skipped ? `${t.applyLeft}: ${x.skipped}` : x.what}</span>
      ${x.why && !x.skipped ? html`<span class="muted small">${x.why}</span>` : null}
    </li>`)}</ul>` : null}
    <span class="tri-run">
      ${ap.stage === 'preview' && n && !none ? html`<button type="button" class="btn btn-primary btn-xs" disabled=${busy}
        onClick=${() => c.triageApply(false)}><span class="btn-label">${t.applyConfirm(n)}</span></button>` : null}
      <button type="button" class="btn btn-ghost btn-xs" onClick=${() => c.triageApplyClose()}>
        <span class="btn-label">${ap.stage === 'preview' && n && !none ? t.applyCancel : t.applyClose}</span></button>
    </span>
  </div>`
}

/** The strip over a task or inbox page: filters with counts, close what can go, sort again */
export function TriageBar({ s, c, items, byKey, more = [] }) {
  const t = T()
  const tr = s.triage ?? {}
  const map = tr.items ?? {}
  const f = s.ui.triageFilter ?? 'all'
  const counts = triageCounts(items, map)
  const closable = items.filter(it => map[triageKey(it)]?.verdict === 'close')
    .map(it => actionRow(it, byKey)).filter(r => r && (r.settle ?? []).length)
  const running = triageRunning(s)
  const last = tr.last
  const keys = useRoving()
  const buckets = flowBucketsOn(s)
  const words = buckets ? bucketDefs(s, language()) : []
  const bc = buckets ? bucketCounts(items, s, byKey, language()) : null
  // with the buckets on the strip counts every row of the page, never only the first ones shown: the sections with
  // more rows load them (round 2: "Planen 3" here, 29 in Work through), and a filter shows them all
  const pending = more.join('|')
  useEffect(() => {
    if (!buckets) return
    for (const id of more) { const [p, sec] = id.split('/'); c.loadMore?.(p, sec) }
  }, [buckets, pending])
  // with the buckets on the strip filters by the bucket words, the same as every row's chip (a filter `b:<id>`)
  const chips = buckets ? html`${['all', ...words.map(b => b.id)].map(k => {
    const v = k === 'all' ? 'all' : `b:${k}`
    const on = (f === v) || (k === 'all' && !String(f).startsWith('b:'))
    return html`<button type="button" role="radio" key=${v} aria-checked=${String(on)} class=${`fchip${on ? ' is-on' : ''}`}
      disabled=${k !== 'all' && !bc[k]} onClick=${() => c.setTriageFilter(v)}>${k === 'all' ? t.triage.filter.all : words.find(b => b.id === k).title}${k !== 'all'
        ? html` <span class="mono">${bc[k]}</span>` : null}</button>`
  })}` : null
  return html`<div class="panel panel-pad tri-bar tri-sort" role="group" aria-label=${buckets ? t.flow.buckets.label : t.triage.label}>
    <span class="fbar-chips" role="radiogroup" aria-label=${buckets ? t.flow.buckets.label : t.triage.label} ref=${keys.ref} onKeyDown=${keys.onKeyDown}>
      ${chips ?? TRIAGE_FILTERS.map(k => html`<button type="button" role="radio" key=${k} aria-checked=${String(f === k)}
        class=${`fchip${f === k ? ' is-on' : ''}`} disabled=${k !== 'all' && !counts[k]} onClick=${() => c.setTriageFilter(k)}>
        ${k !== 'all' ? html`<span class=${`dot tk-${TONE[k]}`} aria-hidden="true"></span>` : null}${t.triage.filter[k]}${k !== 'all' ? html` <span class="mono">${counts[k]}</span>` : null}</button>`)}
    </span>
    ${closable.length && !buckets ? html`<${SettleMenu} rows=${closable} s=${s} c=${c} />` : null}
    <span class="tri-run">
      <span class="muted small">${running ? t.triage.running : last ? t.triage.last({ ...last, cost: centsText(last.cost_ct, language()) }, language()) : t.triage.never}</span>
      <button type="button" class="btn btn-ghost btn-xs" disabled=${running} aria-busy=${running ? 'true' : undefined}
        onClick=${() => c.triageRun(false)} title=${t.triage.rerunTitle}><span class="btn-label">${t.triage.rerun}</span></button>
      <button type="button" class="btn btn-ghost btn-xs" disabled=${running || !last || !!s.ui?.busy?.[TRIAGE_APPLY_BUSY]}
        onClick=${() => c.triageApply(true)} title=${t.triage.applyTitle}><span class="btn-label">${t.triage.apply}</span></button>
    </span>
    <${TriageApply} s=${s} c=${c} />
  </div>`
}

