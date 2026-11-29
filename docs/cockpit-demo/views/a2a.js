// SPDX-License-Identifier: MIT
// The cockpit, the A2A traffic tab: the Overview of this Bridge's A2A journal (tabs Inbound, Outbound, Open,
// Info-only, filters peer and hours), Health per peer and day, and one exchange as its chain (docs/a2a-journal.md).
// It only draws: the rows, their tabs, the counts, waiting on and every "not recorded" come from GET
// /api/a2a/traffic and /api/a2a/exchange, which return what skills/a2a/scripts/a2a_journal.py prints.
// The rules every component keeps stand at the head of components.js.

import { html, useEffect, useState } from '../vendor/htm-preact-3.1.1.module.js'
import { T, language } from '../text.js'
import { Btn, Chip, Empty, StateLine, useRoving } from './parts.js'

const TABS = ['inbound', 'outbound', 'open', 'info_only']
const HOURS = [24, 48, 168, 720]
const TONE = { me: 'warning', peer_human: 'secondary', machine: 'on-surface-muted', none: 'success' }

/** A journal timestamp as the viewer's clock, the day in front when it is not today */
function clockOf(iso, lang, now = Date.now()) {
  if (!iso) return ''
  const d = new Date(iso)
  const time = d.toLocaleTimeString(lang, { hour: '2-digit', minute: '2-digit' })
  return new Date(now).toDateString() === d.toDateString() ? time : `${d.toLocaleDateString(lang, { day: '2-digit', month: '2-digit' })} ${time}`
}

/** Why a gap is not recorded, in the page's language; the server's own words only for a gap it does not know */
function gapWhy(t, step) {
  const why = t.gapWhy[step.what]
  return typeof why === 'function' ? why(t.level[step.level] ?? step.level ?? '') : why ?? step.why ?? ''
}

const durationOf = n => (n == null ? '' : n < 1000 ? `${n} ms` : n < 60000 ? `${(n / 1000).toFixed(1)} s` : `${Math.round(n / 60000)} min`)

/** The filters: the window in hours and one peer or all */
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

/** One exchange as a row of the Overview */
function ExchangeRow({ r, c, lang }) {
  const t = T().a2a
  return html`<tr data-exchange=${r.id}>
    <td class="c-when">${clockOf(r.last_change, lang)}</td>
    <td><span class="mono" title=${r.direction === 'out' ? t.outbound : t.inbound}>${r.direction === 'out' ? '→' : '←'}</span> ${r.peer ?? t.unknownPeer}</td>
    <td>${t.kind[r.kind] ?? r.kind}${r.subject ? html` <span class="muted small">${r.subject}</span>` : null}</td>
    <td>${t.state[r.state] ?? r.state}${r.error ? html` <${Chip} token="danger">${r.error}<//>` : null}</td>
    <td><${StateLine} token=${TONE[r.waiting_on] ?? 'on-surface-muted'} word=${t.waiting[r.waiting_on] ?? r.waiting_on} /></td>
    <td class="small">${r.reason ?? ''}</td>
    <td class="small muted">${t.level[r.recorded_level] ?? r.recorded_level}</td>
    <td class="c-acts"><button type="button" class="btn-link mono small" onClick=${() => c.openA2AExchange(r.id, r.direction)}>${r.task_id ?? r.message_id ?? r.id}</button></td>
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

/** One exchange as its chain: each event with its time, duration and tokens; a gap says it was not recorded */
function ExchangeView({ ex, c, lang }) {
  const t = T().a2a
  if (ex.status === 'loading') return html`<section class="panel panel-pad"><p class="muted">${T().loading}</p></section>`
  if (ex.status !== 'ok' || !ex.data) return html`<section class="panel panel-pad"><p><${StateLine} token="warning" word=${ex.error ?? t.notFound} /></p>
    <${Btn} size="xs" variant="secondary" onClick=${() => c.closeA2AExchange()}>${t.back}<//></section>`
  const { row: r, chain } = ex.data
  return html`<section class="panel panel-pad a2a-exchange" aria-label=${t.exchangeView}>
    <div class="psec-head"><h3 class="sec-title">${t.exchangeTitle(t.kind[r.kind] ?? r.kind, r.peer ?? t.unknownPeer, r.direction === 'out')}</h3>
      <${Btn} size="xs" variant="secondary" onClick=${() => c.closeA2AExchange()}>${t.back}<//></div>
    <p class="small muted mono">${[r.task_id && `task ${r.task_id}`, r.message_id && `message ${r.message_id}`, r.context_id && `context ${r.context_id}`,
      r.trace_id && `trace ${r.trace_id}`].filter(Boolean).join(' · ')}</p>
    <ol class="a2a-chain">${chain.map((step, i) => step.recorded === false
      ? html`<li key=${i} class="a2a-step is-gap"><span class="muted">${t.notRecorded}</span> <span class="small">${t.gap[step.what] ?? step.what}: ${gapWhy(t, step)}</span></li>`
      : html`<li key=${i} class=${`a2a-step${step.event === 'wait' ? ' is-wait' : ''}`}>
        <span class="c-when">${step.ts ? clockOf(step.ts, lang) : step.since ? clockOf(step.since, lang) : ''}</span>
        <strong>${t.event[step.event] ?? step.event}</strong>
        ${step.state ? html` <span>${t.state[step.state] ?? step.state}</span>` : null}
        ${step.where ? html` <span class="muted small">${step.where === 'me' ? t.here : t.atPeer}</span>` : null}
        ${step.waiting_on ? html` <${StateLine} token=${TONE[step.waiting_on] ?? 'on-surface-muted'} word=${t.waiting[step.waiting_on] ?? step.waiting_on} />` : null}
        ${step.duration_ms != null ? html` <span class="mono small">${durationOf(step.duration_ms)}</span>` : null}
        ${step.running_ms != null ? html` <span class="mono small">${t.running(durationOf(step.running_ms))}</span>` : null}
        ${step.tokens != null ? html` <span class="mono small">${t.tokens(step.tokens)}</span>` : null}
        ${step.model ? html` <${Chip}>${step.model}<//>` : null}
        ${step.error || step.cause ? html` <${Chip} token="danger">${step.error ?? step.cause}<//>` : null}
        ${step.verdict ? html` <${Chip}>${step.verdict}<//>` : null}
      </li>`)}</ol>
  </section>`
}

export function A2ATrafficPage({ s, c }) {
  const t = T().a2a
  const lang = language()
  const a = s.a2a ?? { status: 'idle', hours: 48, peer: '' }
  const [tab, setTab] = useState('open')
  useEffect(() => { c.loadA2A({ hours: a.hours, peer: a.peer }) }, [s.model?.seq ?? 0])
  const data = a.data
  return html`<div class="col col-page">
    <header class="page-head"><h2 class="detail-title">${t.title}</h2>
      ${data ? html`<span class="muted small">${t.levelLine(t.level[data.overview.level] ?? data.overview.level, t.share[data.overview.share] ?? data.overview.share)}</span>` : null}</header>
    <${Filters} a=${a} peers=${data?.peers ?? []} c=${c} />
    ${a.exchange ? html`<${ExchangeView} ex=${a.exchange} c=${c} lang=${lang} />` : null}
    ${a.status === 'error' && !data ? html`<div class="panel panel-pad"><${StateLine} token="danger" word=${a.error ?? t.failed} /></div>`
      : !data ? html`<div class="panel panel-pad"><p class="muted">${T().loading}</p></div>`
      : !(data.overview.rows ?? []).length ? html`<div class="panel panel-pad"><${Empty}>${t.empty}<//></div>`
      : html`<${Overview} data=${data} tab=${tab} setTab=${setTab} c=${c} lang=${lang} /><${Health} data=${data} />`}
  </div>`
}
