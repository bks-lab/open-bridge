// SPDX-License-Identifier: MIT
// The cockpit, the A2A traffic tab: the Overview of this Bridge's A2A journal (tabs Inbound, Outbound, Open,
// Info-only, filters peer and hours), Health per peer and day, the Log (every event as written, newest first),
// and one exchange as its chain: every step opens to all its fields, the wording at level content, the raw
// journal lines (docs/a2a-journal.md).
// It only draws: rows, tabs, counts, waiting on, deltas, every "not recorded" and the raw lines come from GET
// /api/a2a/traffic, /api/a2a/log and /api/a2a/exchange, which return what skills/a2a/scripts/a2a_journal.py prints.
// The rules every component keeps stand at the head of components.js.

import { html, useEffect, useState } from '../vendor/htm-preact-3.1.1.module.js'
import { T, language } from '../text.js'
import { Btn, Chip, Empty, StateLine, useRoving } from './parts.js'

const TABS = ['inbound', 'outbound', 'open', 'info_only']
const HOURS = [24, 48, 168, 720]
const TONE = { me: 'warning', peer_human: 'secondary', machine: 'on-surface-muted', none: 'success' }
// the fields a step shows when opened, in this order; session and reason are read from `local`
const FIELDS = ['event', 'direction', 'peer', 'agent', 'message_id', 'task_id', 'context_id', 'trace_id', 'ref', 'state',
  'error', 'stage', 'cause', 'kind', 'turn', 'outcome', 'duration_ms', 'model', 'tokens', 'input_tokens', 'output_tokens',
  'verdict', 'auto', 'what', 'grant', 'count', 'session', 'reason', 'level']

/** A journal timestamp as the viewer's clock, the day in front when it is not today */
function clockOf(iso, lang, now = Date.now()) {
  if (!iso) return ''
  const d = new Date(iso)
  const time = d.toLocaleTimeString(lang, { hour: '2-digit', minute: '2-digit' })
  return new Date(now).toDateString() === d.toDateString() ? time : `${d.toLocaleDateString(lang, { day: '2-digit', month: '2-digit' })} ${time}`
}

/** The viewer's local time to the millisecond */
function localExact(iso, lang) {
  if (!iso) return ''
  const d = new Date(iso)
  return `${d.toLocaleDateString(lang, { year: 'numeric', month: '2-digit', day: '2-digit' })} ${d.toLocaleTimeString(lang,
    { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false })}.${String(d.getMilliseconds()).padStart(3, '0')}`
}

/** Why a gap is not recorded, in the page's language; the server's own words only for a gap it does not know */
function gapWhy(t, step) {
  const why = t.gapWhy[step.what]
  return typeof why === 'function' ? why(t.level[step.level] ?? step.level ?? '') : why ?? step.why ?? ''
}

const durationOf = n => (n == null ? '' : n < 1000 ? `${n} ms` : n < 60000 ? `${(n / 1000).toFixed(1)} s` : `${Math.round(n / 60000)} min`)

/** The filters of the Overview: the window in hours and one peer or all */
function Filters({ a, peers, c }) {
  const t = T().a2a
  return html`<div class="a2a-filters">
    <div class="chip-pick" role="group" aria-label=${t.hoursLabel}>${HOURS.map(h => html`<button type="button" key=${h} data-hours=${String(h)}
      class=${`fchip${a.hours === h ? ' is-on' : ''}`} aria-pressed=${String(a.hours === h)} onClick=${() => c.loadA2A({ hours: h, peer: a.peer })}>${t.hours(h)}</button>`)}</div>
    <label class="a2a-peer"><span class="label-caps">${t.peerLabel}</span>
      <select value=${a.peer} onChange=${e => c.loadA2A({ hours: a.hours, peer: e.currentTarget.value })}>
        <option value="">${t.allPeers}</option>
        ${peers.map(p => html`<option key=${p} value=${p}>${p}</option>`)}
      </select></label>
    <${Btn} size="xs" variant="ghost" icon="reload" label=${t.reload} busy=${a.status === 'loading'} onClick=${() => c.loadA2A({ hours: a.hours, peer: a.peer })} />
  </div>`
}

/** One exchange as a row of the Overview: the whole row opens it */
function ExchangeRow({ r, c, lang }) {
  const t = T().a2a
  const open = () => c.openA2AExchange(r.id, r.direction)
  return html`<tr data-exchange=${r.id} class="a2a-row" tabIndex="0" title=${t.openRow}
      onClick=${open} onKeyDown=${e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault?.(); open() } }}>
    <td class="c-when">${clockOf(r.last_change, lang)}</td>
    <td><span class="mono" title=${r.direction === 'out' ? t.outbound : t.inbound}>${r.direction === 'out' ? '→' : '←'}</span> ${r.peer ?? t.unknownPeer}</td>
    <td>${t.kind[r.kind] ?? r.kind}${r.subject ? html` <span class="muted small">${r.subject}</span>` : null}</td>
    <td>${t.state[r.state] ?? r.state}${r.error ? html` <${Chip} token="danger">${r.error}<//>` : null}</td>
    <td><${StateLine} token=${TONE[r.waiting_on] ?? 'on-surface-muted'} word=${t.waiting[r.waiting_on] ?? r.waiting_on} /></td>
    <td class="small">${r.reason ?? ''}</td>
    <td class="small muted">${t.level[r.recorded_level] ?? r.recorded_level}</td>
    <td class="mono small a2a-id" title=${r.id}>${r.short_id ?? r.id}</td>
  </tr>`
}

function Overview({ data, tab, setTab, c, lang }) {
  const t = T().a2a
  const counts = data.overview.counts ?? {}
  const rows = (data.overview.rows ?? []).filter(r => (r.tabs ?? []).includes(tab))
  const keys = useRoving()
  return html`<section class="panel panel-pad a2a-overview" aria-label=${t.overview}>
    <div class="ptabs" role="tablist" aria-label=${t.overview} ref=${keys.ref} onKeyDown=${keys.onKeyDown}>${TABS.map(id => html`<button type="button" key=${id} role="tab"
      aria-selected=${String(tab === id)} class=${`fchip${tab === id ? ' is-on' : ''}`} onClick=${() => setTab(id)}>
      ${t.tabs[id]} <span class="mono">${counts[id] ?? 0}</span></button>`)}</div>
    ${tab === 'info_only' ? html`<p class="muted small">${t.infoOnlyNote}</p>` : null}
    ${rows.length ? html`<div class="table-wrap"><table class="tbl">
      <thead><tr><th>${t.col.time}</th><th>${t.col.peer}</th><th>${t.col.kind}</th><th>${t.col.state}</th><th>${t.col.waiting}</th>
        <th>${t.col.reason}</th><th>${t.col.level}</th><th>${t.col.exchange}</th></tr></thead>
      <tbody>${rows.map(r => html`<${ExchangeRow} key=${`${r.direction}:${r.id}`} r=${r} c=${c} lang=${lang} />`)}</tbody>
    </table></div>` : html`<${Empty}>${t.noneHere}<//>`}
  </section>`
}

function Health({ data }) {
  const t = T().a2a
  const rows = data.health?.rows ?? []
  if (!rows.length) return null
  return html`<section class="panel panel-pad" aria-label=${t.health}>
    <h3 class="sec-title">${t.health}</h3>
    <div class="table-wrap"><table class="tbl">
      <thead><tr><th>${t.col.day}</th><th>${t.col.peer}</th><th>${t.col.out}</th><th>${t.col.in}</th><th>${t.col.completed}</th>
        <th>${t.col.errors}</th><th>${t.col.refused}</th><th>${t.col.open}</th><th>${t.col.accept}</th><th>${t.col.turn}</th><th>${t.col.tokens}</th><th>${t.col.level}</th></tr></thead>
      <tbody>${rows.map(r => html`<tr key=${`${r.peer} ${r.day}`} data-health=${`${r.peer} ${r.day}`}>
        <td class="c-when">${r.day}</td><td>${r.peer ?? t.unknownPeer}</td><td class="mono">${r.out}</td><td class="mono">${r.in}</td>
        <td class="mono">${r.completed}</td><td class="mono">${r.errors}</td><td class="mono">${r.refused ?? 0}</td><td class="mono">${r.open}</td>
        <td class="mono">${durationOf(r.median_accept_ms)}</td><td class="mono">${durationOf(r.median_turn_ms)}</td><td class="mono">${r.tokens || ''}</td>
        <td class="small muted">${(r.recorded_levels ?? []).map(l => t.level[l] ?? l).join(', ')}${r.level_now && !(r.recorded_levels ?? []).includes(r.level_now) ? ` · ${t.levelNow(t.level[r.level_now] ?? r.level_now)}` : ''}</td>
      </tr>`)}</tbody>
    </table></div>
  </section>`
}

/** One value in full, never cut, with its copy button */
function Value({ name, value, c }) {
  const t = T().a2a
  const text = typeof value === 'object' ? JSON.stringify(value) : String(value)
  const label = t.field[name] ?? name
  return html`<div class="a2a-field" data-field=${name}><dt class="label-caps">${label}</dt>
    <dd><code class="mono a2a-value">${text}</code>
      <${Btn} size="xs" variant="ghost" title=${t.copyField(label)} onClick=${e => { e?.stopPropagation?.(); c.copy(text) }}>${t.copy}<//></dd></div>`
}

/** Every field of one event, in full: the exact time in UTC and here, the ids, what it says */
function StepFields({ step, c, lang }) {
  const t = T().a2a
  const local = step.local ?? {}
  const values = FIELDS.map(k => [k, k === 'session' || k === 'reason' ? local[k] : step[k]]).filter(([, v]) => v != null && v !== '')
  return html`<dl class="a2a-fields">
    <${Value} name="ts_utc" value=${step.ts} c=${c} />
    <${Value} name="ts_local" value=${localExact(step.ts, lang)} c=${c} />
    ${values.map(([k, v]) => html`<${Value} key=${k} name=${k} value=${k === 'level' ? (t.level[v] ?? v) : v} c=${c} />`)}
  </dl>`
}

/** A recorded step: its head opens and closes the panel with every field */
function Step({ step, i, open, toggle, c, lang }) {
  const t = T().a2a
  return html`<li class=${`a2a-step is-recorded${open ? ' is-open' : ''}`} data-step=${String(i)}>
    <button type="button" class="a2a-step-head" aria-expanded=${String(open)} onClick=${() => toggle(i)}>
      <span class="c-when">${clockOf(step.ts, lang)}</span>
      <span class="mono small a2a-delta" title=${t.deltaTitle}>${step.delta_ms ? `+${durationOf(step.delta_ms)}` : ''}</span>
      <strong>${t.event[step.event] ?? step.event}</strong>
      ${step.state ? html` <span>${t.state[step.state] ?? step.state}</span>` : null}
      ${step.where ? html` <span class="muted small">${step.where === 'me' ? t.here : t.atPeer}</span>` : null}
      ${step.duration_ms != null ? html` <span class="mono small">${durationOf(step.duration_ms)}</span>` : null}
      ${step.tokens != null ? html` <span class="mono small">${t.tokens(step.tokens)}</span>` : null}
      ${step.model ? html` <${Chip}>${step.model}<//>` : null}
      ${step.error || step.cause ? html` <${Chip} token="danger">${step.error ?? step.cause}<//>` : null}
      ${step.verdict ? html` <${Chip}>${step.verdict}<//>` : null}
      <span class="a2a-caret" aria-hidden="true">${open ? '▾' : '▸'}</span>
    </button>
    ${open ? html`<${StepFields} step=${step} c=${c} lang=${lang} />` : null}
  </li>`
}

/** The wording at level content, each text folded with its length; below that, why there is none */
function Wording({ data }) {
  const t = T().a2a
  if (data.content_status !== 'recorded') {
    return html`<p class="muted small a2a-nowording">${t.contentNotRecorded(t.level[data.content_level] ?? data.content_level ?? '')}</p>`
  }
  return html`<div class="a2a-wording">${(data.content ?? []).map((x, i) => html`<details key=${i} class="a2a-text">
    <summary><strong>${t.role[x.role] ?? x.role}</strong> <span class="muted small">${t.chars(x.length)}${x.truncated ? ` · ${t.truncated}` : ''}</span></summary>
    ${x.subject ? html`<p class="small"><span class="label-caps">${t.field.subject}</span> ${x.subject}</p>` : null}
    <pre class="a2a-pre">${x.text ?? ''}</pre></details>`)}</div>`
}

/** The exact journal lines of an exchange (events, then content lines), to read and copy */
function RawJson({ raw, c }) {
  const t = T().a2a
  const text = [...(raw?.events ?? []), ...(raw?.content ?? [])].join('\n')
  return html`<div class="a2a-raw">
    <div class="psec-head"><span class="label-caps">${t.rawTitle((raw?.events ?? []).length, (raw?.content ?? []).length)}</span>
      <${Btn} size="xs" variant="secondary" onClick=${() => c.copy(text)}>${t.copyAll}<//></div>
    <pre class="a2a-pre mono">${text}</pre></div>`
}

/** One exchange as its chain: each step opens to all its fields; the wording; the raw lines */
function ExchangeView({ ex, c, lang }) {
  const t = T().a2a
  const [open, setOpen] = useState(() => new Set())
  const [raw, setRaw] = useState(false)
  if (ex.status === 'loading') return html`<section class="panel panel-pad"><p class="muted">${T().loading}</p></section>`
  if (ex.status !== 'ok' || !ex.data) return html`<section class="panel panel-pad"><p><${StateLine} token="warning" word=${ex.error ?? t.notFound} /></p>
    <${Btn} size="xs" variant="secondary" onClick=${() => c.closeA2AExchange()}>${t.back}<//></section>`
  const { row: r, chain } = ex.data
  const toggle = i => setOpen(prev => { const next = new Set(prev); if (next.has(i)) next.delete(i); else next.add(i); return next })
  return html`<section class="panel panel-pad a2a-exchange" aria-label=${t.exchangeView}>
    <div class="psec-head"><h3 class="sec-title">${t.exchangeTitle(t.kind[r.kind] ?? r.kind, r.peer ?? t.unknownPeer, r.direction === 'out')}</h3>
      <span class="mono small a2a-total">${t.total(durationOf(ex.data.total_ms ?? 0))}</span>
      <${Btn} size="xs" variant="ghost" pressed=${raw} onClick=${() => setRaw(!raw)}>${raw ? t.rawHide : t.rawShow}<//>
      <${Btn} size="xs" variant="secondary" onClick=${() => c.closeA2AExchange()}>${t.back}<//></div>
    <p class="small muted mono a2a-ids">${[r.task_id && `task ${r.task_id}`, r.message_id && `message ${r.message_id}`, r.context_id && `context ${r.context_id}`,
      r.trace_id && `trace ${r.trace_id}`].filter(Boolean).join(' · ')}</p>
    <ol class="a2a-chain">${chain.map((step, i) => step.recorded === false
      ? html`<li key=${i} class="a2a-step is-gap"><span class="muted">${t.notRecorded}</span> <span class="small">${t.gap[step.what] ?? step.what}: ${gapWhy(t, step)}</span></li>`
      : step.event === 'wait'
      ? html`<li key=${i} class="a2a-step is-wait"><span class="c-when">${clockOf(step.since, lang)}</span>
          <strong>${t.event.wait}</strong> <${StateLine} token=${TONE[step.waiting_on] ?? 'on-surface-muted'} word=${t.waiting[step.waiting_on] ?? step.waiting_on} />
          <span class="mono small">${t.running(durationOf(step.running_ms))}</span></li>`
      : html`<${Step} key=${i} step=${step} i=${i} open=${open.has(i)} toggle=${toggle} c=${c} lang=${lang} />`)}</ol>
    <h4 class="label-caps a2a-sub">${t.wordingTitle}</h4>
    <${Wording} data=${ex.data} />
    ${raw ? html`<${RawJson} raw=${ex.data.raw} c=${c} />` : null}
  </section>`
}

/** The Log: every event as written, newest first, dense; a row opens its exchange */
function LogView({ a, c, lang }) {
  const t = T().a2a
  const lg = a.log ?? { status: 'idle', data: null, filters: {} }
  const f = { hours: a.hours, peer: '', direction: '', event: '', q: '', ...(lg.filters ?? {}), hours: a.hours }
  const [q, setQ] = useState(f.q)
  useEffect(() => { c.loadA2ALog(f) }, [a.hours])
  const set = patch => c.loadA2ALog({ ...f, ...patch })
  const d = lg.data
  const sel = (label, key, values, all, textOf = v => v) => html`<label class="a2a-peer"><span class="label-caps">${label}</span>
    <select data-filter=${key} value=${f[key]} onChange=${e => set({ [key]: e.currentTarget.value })}>
      <option value="">${all}</option>${values.map(v => html`<option key=${v} value=${v}>${textOf(v)}</option>`)}</select></label>`
  const open = e => { if (e.xid) c.openA2AExchange(e.xid, e.direction) }
  return html`<section class="panel panel-pad a2a-log" aria-label=${t.views.log}>
    <form class="a2a-filters" onSubmit=${e => { e.preventDefault(); set({ q }) }}>
      ${sel(t.directionLabel, 'direction', ['in', 'out'], t.allDirections, v => (v === 'in' ? t.inbound : t.outbound))}
      ${sel(t.peerLabel, 'peer', d?.peers ?? [], t.allPeers)}
      ${sel(t.eventLabel, 'event', d?.event_types ?? [], t.allEvents, v => t.event[v] ?? v)}
      <label class="a2a-peer"><span class="label-caps">${t.searchLabel}</span>
        <input type="search" data-filter="q" value=${q} placeholder=${t.searchPlaceholder} onInput=${e => setQ(e.currentTarget.value)} /></label>
      <${Btn} size="xs" variant="secondary" onClick=${() => set({ q })}>${t.search}<//>
      <${Btn} size="xs" variant="ghost" icon="reload" label=${t.reload} busy=${lg.status === 'loading'} onClick=${() => set({})} />
    </form>
    ${!d ? html`<p class="muted">${lg.status === 'error' ? lg.error ?? t.failed : T().loading}</p>`
      : !d.rows.length ? html`<${Empty}>${t.logEmpty}<//>`
      : html`<p class="small muted">${t.logCount(d.rows.length, d.total)}</p><div class="table-wrap"><table class="tbl a2a-logtbl mono">
        <thead><tr><th>${t.field.ts_utc}</th><th></th><th>${t.col.peer}</th><th>${t.field.event}</th><th>${t.col.state}</th>
          <th>${t.field.message_id}</th><th>${t.field.task_id}</th><th>${t.field.trace_id}</th><th>${t.field.level}</th></tr></thead>
        <tbody>${d.rows.map((e, i) => html`<tr key=${i} class="a2a-row" data-log=${e.xid ?? ''} tabIndex="0" title=${t.openRow}
            onClick=${() => open(e)} onKeyDown=${k => { if (k.key === 'Enter') open(e) }}>
          <td title=${localExact(e.ts, lang)}>${e.ts}</td><td>${e.direction === 'out' ? '→' : '←'}</td><td>${e.peer ?? t.unknownPeer}</td>
          <td>${e.event}</td><td>${e.state ?? e.error ?? e.cause ?? ''}</td>
          <td title=${e.message_id ?? ''}>${(e.message_id ?? '').slice(0, 8)}</td><td title=${e.task_id ?? e.ref ?? ''}>${(e.task_id ?? e.ref ?? '').slice(0, 12)}</td>
          <td title=${e.trace_id ?? ''}>${(e.trace_id ?? '').slice(0, 8)}</td><td>${e.level ?? ''}</td></tr>`)}</tbody>
      </table></div>`}
  </section>`
}

export function A2ATrafficPage({ s, c }) {
  const t = T().a2a
  const lang = language()
  const a = s.a2a ?? { status: 'idle', hours: 48, peer: '' }
  const [tab, setTab] = useState('open')
  const [view, setView] = useState('overview')
  useEffect(() => { c.loadA2A({ hours: a.hours, peer: a.peer }) }, [s.model?.seq ?? 0])
  const data = a.data
  return html`<div class="col col-page">
    <header class="page-head"><h2 class="detail-title">${t.title}</h2>
      ${data ? html`<span class="muted small">${t.levelLine(t.level[data.overview.level] ?? data.overview.level, t.share[data.overview.share] ?? data.overview.share)}</span>` : null}
      <div class="chip-pick a2a-views" role="group" aria-label=${t.viewLabel}>${['overview', 'log'].map(v => html`<button type="button" key=${v} data-view=${v}
        class=${`fchip${view === v ? ' is-on' : ''}`} aria-pressed=${String(view === v)} onClick=${() => setView(v)}>${t.views[v]}</button>`)}</div></header>
    <${Filters} a=${a} peers=${data?.peers ?? []} c=${c} />
    ${a.exchange ? html`<${ExchangeView} key=${`${a.exchange.direction ?? ''}:${a.exchange.id}`} ex=${a.exchange} c=${c} lang=${lang} />` : null}
    ${view === 'log' ? html`<${LogView} a=${a} c=${c} lang=${lang} />`
      : a.status === 'error' && !data ? html`<div class="panel panel-pad"><${StateLine} token="danger" word=${a.error ?? t.failed} /></div>`
      : !data ? html`<div class="panel panel-pad"><p class="muted">${T().loading}</p></div>`
      : !(data.overview.rows ?? []).length ? html`<div class="panel panel-pad"><${Empty}>${t.empty}<//></div>`
      : html`<${Overview} data=${data} tab=${tab} setTab=${setTab} c=${c} lang=${lang} /><${Health} data=${data} />`}
  </div>`
}
