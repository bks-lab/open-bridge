// SPDX-License-Identifier: MIT
// The cockpit, the A2A traffic tab in the approved design (work/tasks/a2a-uebersicht mockup, PR 719): "A2Needs you",
// the tiles, the Overview list with its day groups and the exchange beside it (a drawer on narrow screens) with its
// trace waterfall, its events and the raw journal lines, the A2Log of every event, and A2Health per peer.
// It only draws: needs and what the cockpit can do about them, the tiles, rows, tones, severities, trace marks,
// deltas and every "not recorded" come from GET /api/a2a/traffic, /api/a2a/log and /api/a2a/exchange, which return
// what skills/a2a/scripts/a2a_journal.py computes. What stays here is geometry (the time axis of the trace needs the
// width) and words. ?view= and ?sel= are deep links. The rules every component keeps stand at the head of
// components.js; the styles live in a2a.css under .a2t.

import { html, useEffect, useLayoutEffect, useRef, useState } from '../vendor/htm-preact-3.1.1.module.js'
import { T } from '../text.js'
import { FolderBar } from './header.js'
import { useRoving } from './parts.js'

const A2HOURS = [24, 48, 168, 720]
const A2SEGS = ['all', 'inbound', 'outbound', 'open', 'info_only']
const A2NARROW = 1100
const A2ICON = {
  out: 'M7 17 17 7M8 7h9v9', in: 'M17 7 7 17M16 17H7V8', copy: 'M9 9h11v11H9zM5 15H4V4h11v1', check: 'M20 6 9 17l-5-5',
  x: 'M18 6 6 18M6 6l12 12', chev: 'm9 18 6-6-6-6', back: 'M19 12H5M12 19l-7-7 7-7', search: 'M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM21 21l-4.3-4.3',
  done: 'M20 6 9 17l-5-5', working: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3 2', me: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 8v4M12 16h.01',
  peer: 'M19 21a7 7 0 0 0-14 0M12 13a4 4 0 1 0 0-8 4 4 0 0 0 0 8z', failed: 'M18 6 6 18M6 6l12 12', unknown: 'M9.1 9a3 3 0 0 1 5.8 1c0 2-3 2.5-3 4.5M12 18h.01',
  machine: 'M4 7h16v10H4zM9 21h6M12 17v4', reload: 'M20 11a8 8 0 1 0-2.34 5.66M20 4v7h-7',
}
const A2TONE_TK = { done: 'tk-success', working: 'tk-on-surface-muted', me: 'tk-warning', peer: 'tk-secondary', failed: 'tk-danger', unknown: '' }
const A2WAIT_TK = { me: 'tk-warning', peer_human: 'tk-secondary', machine: 'tk-on-surface-muted' }
const A2SEV_TK = { err: 'tk-danger', wait: 'tk-warning', ok: 'tk-success', info: 'tk-on-surface-muted' }
const A2LOG_KEYS = ['state', 'error', 'cause', 'count', 'stage', 'model', 'duration_ms', 'tokens', 'what', 'verdict']
const A2EV_KEYS = ['state', 'error', 'cause', 'count', 'stage', 'kind', 'model', 'turn', 'duration_ms', 'tokens', 'outcome', 'what', 'verdict', 'auto']
const A2ERR_TYPES = ['send_failed', 'poll_failed', 'refused']
const A2NICE = [1, 2, 5, 10, 20, 50, 100, 200, 250, 500, 1000, 2000, 5000, 10000, 15000, 30000, 60000, 120000, 300000, 600000, 1800000, 3600000]

const A2Icon = ({ name, size = 14, sw = 1.75 }) => html`<svg class="icon" width=${size} height=${size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
  stroke-width=${sw} stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d=${A2ICON[name]} /></svg>`

// ---------------------------------------------------------------- time and numbers (words only; the figures come from the server)
const a2Pad2 = (n, w = 2) => String(n).padStart(w, '0')
const a2Ms = iso => (typeof iso === 'number' ? iso : Date.parse(iso))
function a2Clock(iso, withMs = false) {
  const d = new Date(a2Ms(iso))
  const s = `${a2Pad2(d.getHours())}:${a2Pad2(d.getMinutes())}:${a2Pad2(d.getSeconds())}`
  return withMs ? `${s}.${a2Pad2(d.getMilliseconds(), 3)}` : s
}
const a2AbsTime = iso => { const d = new Date(a2Ms(iso)); return `${a2Pad2(d.getDate())}.${a2Pad2(d.getMonth() + 1)}.${d.getFullYear()}, ${a2Clock(iso, true)}` }
function a2Dur(n, a) {
  if (n == null || Number.isNaN(n)) return ''
  const u = a.dur
  n = Math.max(0, Math.round(n))
  if (n < 1000) return u.ms(n)
  if (n < 10000) return u.s((n / 1000).toFixed(1).replace('.', a.decimal))
  const s = Math.round(n / 1000)
  if (s < 60) return u.s(s)
  const m = Math.floor(s / 60)
  if (m < 10) return `${u.min(m)} ${u.s(s % 60)}`
  if (m < 60) return u.min(m)
  const h = Math.floor(m / 60)
  if (h < 24) return `${u.h(h)} ${u.min(m % 60)}`
  return `${u.d(Math.floor(h / 24))} ${u.h(h % 24)}`
}
function a2Cdur(n, a) {
  if (n < 60000) return a2Dur(n, a)
  const s = Math.round(n / 1000), m = Math.floor(s / 60)
  return m < 60 ? `${m}:${a2Pad2(s % 60)} min` : `${Math.floor(m / 60)}:${a2Pad2(m % 60)} h`
}
function a2RelTime(iso, now, a) {
  const d = now - a2Ms(iso)
  return d < 60000 ? a.list.justNow : a.list.ago(a2Dur(d, a).replace(/ \d+ s$/, ''))
}
const a2DayKey = t => { const d = new Date(t); return `${d.getFullYear()}-${a2Pad2(d.getMonth() + 1)}-${a2Pad2(d.getDate())}` }
function a2DayLabel(t, now, a) {
  const today = new Date(now); today.setHours(0, 0, 0, 0)
  const d = new Date(t); d.setHours(0, 0, 0, 0)
  const diff = Math.round((today - d) / 86400000)
  const date = `${a2Pad2(d.getDate())}.${a2Pad2(d.getMonth() + 1)}.`
  return [diff === 0 ? a.list.today : diff === 1 ? a.list.yesterday : a.list.weekdays[d.getDay()], date]
}
const a2ShortId = id => (!id ? '' : id.length > 16 ? `${id.slice(0, 8)}…${id.slice(-4)}` : id)
const a2Initials = p => (!p ? '?' : p.split(/[-_. ]+/).filter(Boolean).slice(0, 2).map(w => w[0].toUpperCase()).join(''))
const a2Num = (n, a) => new Intl.NumberFormat(a.locale).format(n)
const a2KeyOf = r => `${r.direction}:${r.id}`
const a2SplitKey = k => { const i = k.indexOf(':'); return [k.slice(0, i), k.slice(i + 1)] }
const a2EvKey = (k, e) => `${k}@${e.ts}@${e.event}`
const a2IsNarrow = () => (globalThis.innerWidth ?? 1440) < A2NARROW

// ---------------------------------------------------------------- small parts
function a2UseTip() {
  const [tip, setTip] = useState(null)
  const on = spec => ({
    onPointerEnter: e => setTip({ spec, x: e.clientX ?? 0, y: e.clientY ?? 0 }),
    onPointerMove: e => setTip(cur => (cur ? { ...cur, x: e.clientX ?? 0, y: e.clientY ?? 0 } : cur)),
    onPointerLeave: () => setTip(null),
  })
  const el = tip ? html`<div class="tip" role="tooltip" style=${{ left: `${Math.min(tip.x + 14, (globalThis.innerWidth ?? 1440) - 350)}px`, top: `${tip.y + 16}px` }}>
    ${tip.spec.title ? html`<div class="tt">${tip.spec.title}</div>` : null}
    ${tip.spec.value ? html`<div class="tv">${tip.spec.value}</div>` : null}
    ${tip.spec.rows?.length ? html`<dl>${tip.spec.rows.map(([k, v], i) => html`<dt key=${`k${i}`}>${k}</dt><dd key=${`v${i}`}>${v}</dd>`)}</dl>` : null}
    ${tip.spec.note ? html`<p>${tip.spec.note}</p>` : null}</div>` : null
  return [on, el]
}

const A2Dir = ({ d, a }) => html`<span role="img" class=${`dir ${d}`} title=${d === 'out' ? a.outbound : a.inbound} aria-label=${d === 'out' ? a.outbound : a.inbound}><${A2Icon} name=${d} size=${14} sw=${2} /></span>`
const A2PeerBadge = ({ p }) => html`<span class=${`pb${p ? '' : ' is-unknown'}`} aria-hidden="true">${a2Initials(p)}</span>`
function A2StChip({ r, a }) {
  const tone = r.tone || 'working'
  return html`<span class=${`st ${A2TONE_TK[tone] ?? ''}${tone === 'unknown' ? ' is-unknown' : ''}`}><${A2Icon} name=${tone} size=${12} sw=${2} /><span>${a.state[r.state] ?? r.state}</span></span>`
}
const A2WtChip = ({ w, a }) => (!w || w === 'none' ? null
  : html`<span class=${`wt ${A2WAIT_TK[w] ?? ''}`}><span class="dot"></span><span class="k">${a.waitingOn}</span>${a.waiting[w] ?? w}</span>`)
const A2Ep = ({ v }) => (v ? html`<span class="ep">${v}</span>` : null)
const A2Cp = ({ text, label = '', cls = '', c, a }) => html`<button type="button" class=${`cp ${cls}`} title=${a.copyValue}
  onClick=${e => { e?.stopPropagation?.(); c.copy(String(text)) }}><${A2Icon} name="copy" size=${12} /><span>${label}</span></button>`
function A2Pills({ e, keys, limit = 99 }) {
  return keys.filter(k => e[k] != null && !(k === 'count' && e[k] === 1)).slice(0, limit).map(k => {
    const cls = k === 'error' || k === 'cause' ? ' err' : (k === 'state' && e[k] === 'completed') || (k === 'verdict' && e[k] === 'approve') ? ' ok' : k === 'what' ? ' wait' : ''
    return html`<span key=${k} class=${`kv${cls}`}><i>${k}=</i>${String(e[k])}</span>`
  })
}
const a2PeerName = (p, a) => p ?? a.unknownPeer
function a2TitleOf(r, a) {
  const kind = a.kind[r.kind] ?? r.kind
  if (r.direction === 'out') return a.titleOut(kind, a2PeerName(r.peer, a))
  return r.peer ? a.titleIn(kind, r.peer) : a.titleInUnknown(kind)
}
const a2KeyAct = fn => e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault?.(); fn() } }

// ---------------------------------------------------------------- A2Needs you
function A2Needs({ needs, sel, a, c, select, now }) {
  const [all, setAll] = useState(false)
  const grid = useRef(null)
  const [cols, setCols] = useState(5)
  useLayoutEffect(() => {
    const el = grid.current
    if (!el || typeof ResizeObserver === 'undefined') return undefined
    const fit = () => setCols(Math.max(1, Math.floor((el.clientWidth + 8) / 268)))
    fit()
    const ro = new ResizeObserver(fit)
    ro.observe(el)
    return () => ro.disconnect()
  }, [needs.length])
  if (!needs.length) return html`<section class="nd-wrap"><div class="nd-head"><h3 class="sec-title">${a.needs.title}</h3><span class="muted small">${a.needs.none}</span></div></section>`
  const shown = all ? needs : needs.slice(0, cols)
  return html`<section class="nd-wrap" aria-label=${a.needs.title}>
    <div class="nd-head"><h3 class="sec-title">${a.needs.title} <span class="pbadge">${needs.length}</span></h3>
      <span class="muted small">${a.needs.scope}</span>
      ${needs.length > cols ? html`<button type="button" class="btn btn-ghost btn-xs nd-more" onClick=${() => setAll(!all)}>${all ? a.needs.less : a.needs.more(needs.length - cols)}</button>` : null}</div>
    <div class="nd-grid" ref=${grid}>${shown.map(it => {
      const tk = it.state === 'awaiting_approval' ? 'tk-warning' : it.tone === 'failed' || it.error ? 'tk-danger' : 'tk-warning'
      const what = it.what === 'poll_failed' ? a.needs.what.poll_failed(it.polls) : a.needs.what[it.what] ?? (a.state[it.what] ?? it.what)
      const hint = it.what === 'awaiting_approval' && it.agent ? a.needs.held(it.agent)
        : it.twin ? a.needs.twin(it.twin.direction === 'in' ? a.inbound : a.outbound, it.twin.short_id, a.state[it.twin.state] ?? it.twin.state) : ''
      const can = it.can ?? { ok: false, why: 'no_backend' }
      const run = e => { e?.stopPropagation?.(); if (!can.ok) return; if (can.verb === 'a2a_follow_up') c.a2aFollowUp(can.args.peer, can.args.task); else select(it.key) }
      return html`<article key=${it.key} class=${`nd ${tk}${sel === it.key ? ' is-sel' : ''}`} tabIndex="0" data-k=${it.key}
          onClick=${() => select(it.key)} onKeyDown=${a2KeyAct(() => select(it.key))}>
        <div class="nd-top"><${A2Dir} d=${it.direction} a=${a} /><${A2PeerBadge} p=${it.peer} /><span class="nd-peer">${a2PeerName(it.peer, a)}</span>
          <span class="nd-age" title=${a2AbsTime(it.since)}>${a.needs.since(a2Dur(now - a2Ms(it.since), a))}</span></div>
        <div class="nd-what"><span>${what}</span><${A2Ep} v=${it.error} /></div>
        ${hint ? html`<div class="nd-hint">${hint}</div>` : null}
        <div class="nd-acts"><button type="button" class="btn btn-primary btn-xs" disabled=${!can.ok} title=${can.ok ? undefined : a.needs.why[can.why] ?? can.why}
            onClick=${run}>${a.needs.act[it.action] ?? it.action}</button>
          <button type="button" class="btn btn-ghost btn-xs" onClick=${e => { e?.stopPropagation?.(); select(it.key) }}>${a.needs.open}</button></div>
      </article>`
    })}</div></section>`
}

// ---------------------------------------------------------------- tiles
function A2Kpis({ k, a, onPick }) {
  if (!k) return null
  const e = k.errors
  const parts = ['send', 'poll', 'refused'].filter(p => e[p]).map(p => a.kpi.errPart[p](e[p])).join(', ') || a.kpi.errNone
  const tiles = [
    { id: 'open', n: k.open.n, l: a.kpi.open, s: a.kpi.openSub(k.open.inbound, k.open.outbound) },
    { id: 'me', n: k.me.n, l: a.kpi.me, s: a.kpi.meSub(k.me.approvals, k.me.n - k.me.approvals), loud: k.me.n ? 'tk-warning' : '' },
    { id: 'err', n: e.n, l: a.kpi.err, s: parts, loud: e.n ? 'tk-danger' : '' },
    { id: 'med', n: k.answer.median_ms == null ? a.kpi.medNone : a2Dur(k.answer.median_ms, a), l: a.kpi.med, s: a.kpi.medSub(k.answer.n) },
    { id: 'tok', n: a2Num(k.tokens_24h, a), l: a.kpi.tok, s: a.kpi.tokSub },
  ]
  return html`<ul class="kpis" aria-label=${a.kpi.open}>${tiles.map(x => html`<li key=${x.id}><button type="button" class=${`kt${x.loud ? ` is-loud ${x.loud}` : ''}`}
    title=${a.kpi.tip[x.id]} onClick=${() => onPick(x.id)}><span class="kt-n">${x.n}</span><span class="kt-l">${x.l}</span><span class="kt-s">${x.s}</span></button></li>`)}</ul>`
}

// ---------------------------------------------------------------- the list
function A2List({ rows, counts, seg, setSeg, sel, select, a, now }) {
  const keys = useRoving()
  const filtered = seg === 'all' ? rows : rows.filter(r => (r.tabs ?? []).includes(seg))
  const groups = []
  for (const r of filtered) {
    const dk = a2DayKey(a2Ms(r.last_change))
    const g = groups[groups.length - 1]
    if (g && g.dk === dk) g.rows.push(r); else groups.push({ dk, rows: [r] })
  }
  return html`<section class="panel mas" aria-label=${a.views.overview}>
    <div class="mas-head"><div class="seg tight" role="tablist" aria-label=${a.views.overview} ref=${keys.ref} onKeyDown=${keys.onKeyDown}>${A2SEGS.map(id => html`<button
      type="button" role="tab" key=${id} class=${`seg-btn${seg === id ? ' is-on' : ''}`} aria-selected=${String(seg === id)} onClick=${() => setSeg(id)}>${a.tabs[id]} <span class="cnt">${counts[id] ?? 0}</span></button>`)}</div></div>
    <div role="list" aria-label=${a.list.listLabel}>${!filtered.length
      ? html`<div class="empty-big"><b>${seg === 'info_only' ? a.list.infoTitle : a.list.emptyTitle}</b><span>${seg === 'info_only' ? a.list.infoBody : a.list.emptyBody}</span></div>`
      : groups.map(g => {
        const [w, date] = a2DayLabel(a2Ms(g.rows[0].last_change), now, a)
        return html`<div key=${g.dk}><div class="day"><span class="sec-title">${w}</span><span class="small muted">${date}</span><span class="n">${a.list.exchanges(g.rows.length)}</span></div>
          ${g.rows.map(r => html`<${A2Row} key=${a2KeyOf(r)} r=${r} sel=${sel} select=${select} a=${a} now=${now} />`)}</div>`
      })}</div></section>`
}

function A2Row({ r, sel, select, a, now }) {
  const k = a2KeyOf(r)
  const subj = r.subject ? html`<span title=${a.list.subjSubject}>${r.subject}</span>`
    : r.question ? html`<span title=${a.list.subjContent}>${r.question}</span>`
    : html`<span>${a.kind[r.kind] ?? r.kind} · <span class="mono">${r.short_id ?? r.id}</span></span>`
  return html`<div class=${`xr${sel === k ? ' is-sel' : ''}`} role="listitem" tabIndex="0" data-k=${k} onClick=${() => select(k)} onKeyDown=${a2KeyAct(() => select(k))}>
    <${A2Dir} d=${r.direction} a=${a} /><${A2PeerBadge} p=${r.peer} />
    <div class="xr-main">
      <div class="xr-l1"><span class="xr-peer">${a2PeerName(r.peer, a)}</span><span class="xr-time" title=${a2AbsTime(r.last_change)}>${a2RelTime(r.last_change, now, a)}</span></div>
      <div class="xr-subj">${subj}</div>
      <div class="xr-chips"><${A2StChip} r=${r} a=${a} /><${A2WtChip} w=${r.waiting_on} a=${a} /><${A2Ep} v=${r.error} />${r.count > 1 ? html`<span class="kv"><i>count=</i>${r.count}</span>` : null}</div>
    </div></div>`
}

// ---------------------------------------------------------------- the A2Log
function A2Log({ lg, sel, hl, logDir, setLogDir, types, toggleType, clearTypes, q, setQ, onSearch, onPick, a, tipOn }) {
  const d = lg?.data
  const rows = d?.rows ?? []
  const counts = d?.counts ?? {}
  const kinds = Object.keys(counts).sort()
  let lastDay = null
  return html`<section class="panel mas" aria-label=${a.views.log}>
    <div class="lg-head">
      <div class="lg-tools">
        <div class="seg tight" role="group" aria-label=${a.log.dirLabel}>${['all', 'in', 'out'].map(v => html`<button type="button" key=${v}
          class=${`seg-btn${logDir === v ? ' is-on' : ''}`} aria-pressed=${String(logDir === v)} onClick=${() => setLogDir(v)}>${a.log.dir[v]}</button>`)}</div>
        <label class="lg-search"><${A2Icon} name="search" size=${14} /><input type="search" placeholder=${a.log.search} aria-label=${a.log.search} value=${q}
          onInput=${e => setQ(e.currentTarget.value)} onKeyDown=${e => { if (e.key === 'Enter') onSearch(e.currentTarget.value) }} onChange=${e => onSearch(e.currentTarget.value)} /></label>
      </div>
      <div class="lg-types" role="group" aria-label=${a.log.typeLabel}>${kinds.map(ty => html`<button type="button" key=${ty} class=${`fchip${types.has(ty) ? ' is-on' : ''}`}
        aria-pressed=${String(types.has(ty))} title=${a.event[ty] ?? ty} onClick=${() => toggleType(ty)}>${ty} <span class="cnt">${counts[ty]}</span></button>`)}
        ${types.size ? html`<button type="button" class="btn btn-link small" onClick=${clearTypes}>${a.log.allTypes}</button>` : null}</div>
    </div>
    <div class="lg-colh"><span>${a.log.cols.time}</span><span></span><span>${a.log.cols.peer}</span><span>${a.log.cols.event}</span><span class="x">${a.log.cols.exchange}</span><span class="f">${a.log.cols.fields}</span></div>
    ${!d ? html`<div class="empty-big"><span>${lg?.status === 'error' ? lg.error ?? a.failed : a.loading}</span></div>`
      : !rows.length ? html`<div class="empty-big"><b>${a.log.emptyTitle}</b><span>${a.log.emptyBody}</span></div>`
      : rows.map((e, i) => {
        const k = `${e.direction}:${e.xid}`
        const dk = a2DayKey(a2Ms(e.ts))
        let sep = null
        if (dk !== lastDay) { lastDay = dk; const [w, date] = a2DayLabel(a2Ms(e.ts), Date.now(), a); sep = html`<div class="lday">${w} ${date}</div>` }
        const sev = e.sev === 'nr' ? 'info' : e.sev || 'info'
        const isHl = hl && hl === a2EvKey(k, e)
        return html`<div key=${`${e.ts}${e.event}${i}`}>${sep}<div class=${`lr sev-${sev}${sel === k ? ' is-ex' : ''}${isHl ? ' is-hl' : ''}`} tabIndex="0" data-k=${k}
            onClick=${() => onPick(k, e)} onKeyDown=${a2KeyAct(() => onPick(k, e))}
            ...${tipOn({ title: a.event[e.event] ?? e.event, rows: [[a.log.tip.time, a2AbsTime(e.ts)], [a.log.tip.exchange, e.xid ?? ''],
              [a.log.tip.direction, e.direction === 'out' ? a.outbound : a.inbound], [a.log.tip.level, e.level ?? '']], note: a.log.tip.click })}>
          <span class="t">${a2Clock(e.ts, true)}</span><span class="g"><${A2Icon} name=${e.direction} size=${12} sw=${2} /></span><span class="p">${a2PeerName(e.peer, a)}</span>
          <span class="e">${e.event}</span><span class="x">${a2ShortId(e.xid).slice(0, 8)}</span><span class="f"><${A2Pills} e=${e} keys=${A2LOG_KEYS} limit=${4} /></span></div></div>`
      })}
    ${d ? html`<div class="lg-foot">${a.log.foot(rows.length, d.total)}</div>` : null}
  </section>`
}

// ---------------------------------------------------------------- the trace waterfall
function a2ScaleFor(points, width) {
  const ps = [...new Set(points.map(p => Math.max(0, Math.round(p))))].sort((x, y) => x - y)
  if (ps[0] !== 0) ps.unshift(0)
  const segs = []
  for (let i = 0; i < ps.length - 1; i++) segs.push({ a: ps[i], b: ps[i + 1], d: ps[i + 1] - ps[i], brk: false })
  for (const s of [...segs].sort((x, y) => y.d - x.d)) {
    const rest = segs.filter(o => o !== s && !o.brk).reduce((n, o) => n + o.d, 0)
    if (s.d >= 10000 && s.d >= 3 * rest) s.brk = true; else break
  }
  const PADL = 8, PADR = 14
  const nb = segs.filter(s => s.brk).length
  const lin = segs.filter(s => !s.brk).reduce((n, s) => n + s.d, 0)
  const usable = width - PADL - PADR
  let BW = Math.min(190, Math.max(72, usable * 0.24))
  if (!lin) BW = nb ? Math.max(64, (usable - 24) / nb) : 0
  const k = lin ? (usable - BW * nb) / lin : 0
  let x = PADL + (lin ? 0 : (nb ? 0 : 24))
  for (const s of segs) { s.x0 = x; s.w = s.brk ? BW : s.d * k; x += s.w; s.x1 = x }
  const X = v => {
    if (v <= 0 || !segs.length) return PADL
    for (const s of segs) if (v <= s.b) return s.brk ? s.x0 + (s.d ? (v - s.a) / s.d : 0) * s.w : s.x0 + (v - s.a) * k
    return segs[segs.length - 1].x1
  }
  return { X, segs, k }
}
function a2FmtTick(v, a) {
  if (v === 0) return '0'
  if (v < 1000) return a.dur.ms(v)
  if (v < 60000) return a.dur.s((v / 1000).toLocaleString(a.locale, { maximumFractionDigits: 2 }))
  return a2Dur(v, a)
}

function A2Waterfall({ ex, a, tipOn, onMark }) {
  const host = useRef(null)
  const [width, setWidth] = useState(0)
  useLayoutEffect(() => {
    const el = host.current
    if (!el) return undefined
    const fit = () => setWidth(el.clientWidth || 0)
    fit()
    if (typeof ResizeObserver === 'undefined') return undefined
    const ro = new ResizeObserver(fit)
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  const tr = ex.trace
  const r = ex.row
  if (!tr) return null
  const full = width || 720
  const lab = full < 520 ? 92 : 118
  const W = Math.max(200, full - lab)
  const t0 = a2Ms(tr.t0)
  const pts = [0, tr.end_ms]
  for (const m of tr.marks) { if (m.a != null) pts.push(m.a); if (m.b != null) pts.push(m.b); if (m.kind === 'hop') pts.push(m.from.at, m.to.at) }
  const sc = a2ScaleFor(pts, W)
  const X = sc.X
  const step = A2NICE.find(s => s * sc.k >= 64) ?? A2NICE[A2NICE.length - 1]
  const ticks = [{ v: 0, x: X(0) }]
  for (const s of sc.segs.filter(x => !x.brk && x.d > 0)) for (let v = Math.ceil(s.a / step) * step; v <= s.b; v += step) ticks.push({ v, x: X(v) })
  if (!tr.open && tr.end_ms > 0) ticks.push({ v: tr.end_ms, x: X(tr.end_ms), end: true })
  const kept = []
  let lastX = -1e9
  for (const tk of ticks.sort((p, q) => p.x - q.x)) {
    if (tk.x - lastX < 58 && !tk.end) continue
    if (tk.end && kept.length && tk.x - kept[kept.length - 1].x < 58) kept.pop()
    kept.push(tk); lastX = tk.x
  }
  const brks = sc.segs.filter(s => s.brk)
  const nowX = tr.open ? X(tr.end_ms) : null
  const decor = html`${kept.filter(tk => tk.v !== 0).map(tk => html`<span key=${`g${tk.x}`} class="wf-grid" style=${{ left: `${tk.x}px` }}></span>`)}
    ${brks.map(s => html`<span key=${`b${s.x0}`} class="wf-brk" style=${{ left: `${s.x0}px`, width: `${s.w}px` }}></span>`)}
    ${nowX != null ? html`<span class="wf-now" style=${{ left: `${nowX}px` }}></span>` : null}`
  const time = v => a2Clock(t0 + v, true)
  const notes = {
    broker: tr.notes?.broker ? a.trace.notes[tr.notes.broker.code] : '',
    peer: !tr.notes?.peer ? '' : tr.notes.peer.code === 'own_journal' ? a.trace.notes.own_journal(tr.notes.peer.peer)
      : tr.notes.peer.code === 'not_reached' ? a.trace.notes.not_reached(tr.notes.peer.error, tr.notes.peer.stage) : a.trace.notes[tr.notes.peer.code] ?? '',
  }
  const out = tr.direction === 'out'
  const lanes = [['me', a.trace.lanes.me, out ? a.trace.sub.skill : (tr.agent ? `agents/${tr.agent}` : a.trace.sub.here)],
    ['broker', a.trace.lanes.broker, ''], ['peer', a.trace.lanes.peer, a2PeerName(r.peer, a)]]
  const hop = tr.marks.some(m => m.kind === 'hop')
  const rank = { err: 3, wait: 2, ok: 1, info: 0 }
  const laneOf = id => {
    const marks = tr.marks.filter(m => m.lane === id)
    const parts = []
    for (const [n, m] of marks.filter(x => x.kind === 'nr').entries()) {
      const l = X(m.a), w = Math.max(6, X(m.b) - l)
      const label = m.what === 'peer_steps' ? a.trace.nr.peer_steps : a.trace.nr.steps
      const why = m.what === 'peer_steps' ? a.gapWhy.peer_steps : a.gapWhy.steps(m.level)
      parts.push(html`<span key=${`nr${n}`} class="wf-mk wf-nr" style=${{ left: `${l}px`, width: `${w}px` }}
        ...${tipOn({ title: label, rows: [[a.trace.span, a2Dur(m.b - m.a, a)], [a.trace.recorded, a.trace.levelOf(m.level)]], note: why })}></span>`)
      if (w > 170) parts.push(html`<span key=${`nrl${n}`} class="wf-in nr" style=${{ left: `${l + 16}px` }}>${a.trace.nr.label}</span>`)
    }
    for (const [n, m] of marks.filter(x => x.kind === 'wait').entries()) {
      const l = X(m.a), w = Math.max(4, X(m.b) - l)
      const cls = m.who === 'me' ? 'tk-warning' : m.who === 'peer_human' ? 'tk-secondary w-peer' : 'tk-on-surface-muted'
      const who = a.waiting[m.who] ?? m.who
      const spec = m.what === 'approval' ? { title: a.trace.approvalTitle, note: a.trace.decided(m.verdict, m.auto) }
        : m.what === 'peer' ? { title: a.trace.peerTitle, note: a.trace.peerNote } : { title: a.trace.openTitle(who), note: a.trace.openNote }
      const label = m.what === 'approval' ? a.trace.approval(a2Dur(m.b - m.a, a)) : m.what === 'open' ? a.trace.openLabel(who) : ''
      parts.push(html`<span key=${`w${n}`} class=${`wf-mk wf-wait ${cls}${m.inner ? ' inner' : ''}`} style=${{ left: `${l}px`, width: `${w}px` }}
        data-i=${m.i ?? undefined} onClick=${m.i != null ? () => onMark(m.i) : undefined}
        ...${tipOn({ ...spec, value: a2Dur(m.b - m.a, a), rows: [[a.trace.fromTo.from, time(m.a)], [a.trace.fromTo.to, m.open ? a.trace.now : time(m.b)]] })}></span>`)
      if (label && w > label.length * 6.4 + 42) parts.push(html`<span key=${`wl${n}`} class="wf-in" style=${{ left: `${l + 22}px` }}>${label}</span>`)
    }
    for (const [n, m] of marks.filter(x => x.kind === 'bar').entries()) {
      const l = X(m.a), w = Math.max(4, X(m.b) - l)
      parts.push(html`<span key=${`bar${n}`} class="wf-mk wf-bar tk-on-surface-muted" style=${{ left: `${l}px`, width: `${w}px` }} data-i=${m.i} onClick=${() => onMark(m.i)}
        ...${tipOn({ title: a.trace.model(m.model, a2Dur(m.duration_ms ?? m.b - m.a, a), m.tokens != null ? a2Num(m.tokens, a) : null),
          rows: [[a.trace.fromTo.from, time(m.a)], [a.trace.fromTo.to, time(m.b)], [a.trace.fromTo.dur, a2Dur(m.b - m.a, a)]] })}></span>`)
    }
    const dots = marks.filter(x => x.kind === 'dot').map(x => ({ ...x, x: X(x.a) })).sort((p, q) => p.x - q.x)
    const groups = []
    for (const d of dots) { const g = groups[groups.length - 1]; if (g && d.x - g[g.length - 1].x < 11) g.push(d); else groups.push([d]) }
    for (const [n, g] of groups.entries()) {
      const top = g.reduce((p, q) => (rank[q.sev] > rank[p.sev] ? q : p))
      const rows = g.map(d => { const e = ex.chain[d.i] ?? {}; return [a2Clock(e.ts, true), `${a.event[e.event] ?? e.event}${e.state ? ` ${e.state}` : ''}${e.error ? ` ${e.error}` : ''}`] })
      const first = ex.chain[top.i] ?? {}
      parts.push(html`<span key=${`d${n}`} class=${`wf-mk wf-dot sev-${top.sev} ${A2SEV_TK[top.sev] ?? ''}`} style=${{ left: `${g[0].x}px` }} data-i=${top.i} onClick=${() => onMark(top.i)}
        ...${tipOn({ title: g.length > 1 ? a.trace.group(g.length, a2Dur(g[g.length - 1].a - g[0].a, a)) : (a.event[first.event] ?? first.event), rows, note: a.trace.clickHint })}>${g.length > 1 ? html`<span class="n">${g.length}</span>` : null}</span>`)
    }
    if (notes[id] && (!marks.length || (id === 'peer' && !marks.some(x => x.kind === 'nr')))) {
      parts.push(html`<span key="note" class="wf-note" style=${{ left: `${X(0) + (hop || marks.length ? 14 : 0)}px` }}>${notes[id]}</span>`)
    }
    return parts
  }
  const axis = []
  for (const tk of kept) {
    if (nowX != null && Math.abs(tk.x - nowX) < 40) continue
    const cls = tk.x < 20 ? ' first' : tk.x > W - 30 ? ' last' : ''
    axis.push(html`<span key=${`t${tk.x}`} class=${`wf-tick${cls}`} style=${{ left: `${tk.x}px` }}>${a2FmtTick(tk.v, a)}</span>`)
  }
  for (const s of brks) axis.push(html`<span key=${`bl${s.x0}`} class="wf-brklab" style=${{ left: `${s.x0 + s.w / 2}px` }} ...${tipOn({ title: a.trace.cut, value: a2Dur(s.d, a), note: a.trace.cutNote })}>${a2Dur(s.d, a)}</span>`)
  if (nowX != null) axis.push(html`<span key="now" class="wf-tick last is-now" style=${{ left: `${nowX}px` }}>${a.trace.now}</span>`)
  const laneY = { me: 58, broker: 98, peer: 138 }
  const single = tr.marks.filter(m => m.kind === 'dot').length === 1 && !tr.open
  return html`<div class="wf" ref=${host} style=${{ '--lab': `${lab}px` }}>
    <div class="wf-row axis"><div class="wf-lab"><span class="mono-label" title=${a2AbsTime(tr.t0)}>${a.trace.from(a2Clock(tr.t0))}</span></div><div class="wf-track">${axis}</div></div>
    ${lanes.map(([id, name, sub]) => html`<div key=${id} class="wf-row" data-lane=${id}><div class="wf-lab"><b>${name}</b><span title=${sub}>${sub}</span></div>
      <div class="wf-track">${decor}${laneOf(id)}</div></div>`)}
    <svg class="wf-hops" width=${W} height=${158}>${tr.marks.filter(m => m.kind === 'hop').map((h, n) => html`<line key=${n} x1=${X(h.from.at)} y1=${laneY[h.from.lane] + 6} x2=${X(h.to.at)} y2=${laneY[h.to.lane] - 6} />`)}</svg>
    ${single ? html`<p class="wf-single">${a.trace.single(r.count)}</p>` : null}
  </div>`
}

// ---------------------------------------------------------------- events of one exchange
const A2DERIVED = new Set(['at_ms', 'delta_ms', 'where', 'sev'])
const a2CarriesWording = e => e.event === 'prepared' || e.event === 'received' || (e.event === 'state' && e.state === 'completed')

function A2Events({ k, ex, open, toggle, hl, a, c, now }) {
  const r = ex.row
  const real = ex.chain.filter(e => e.ts)
  const rawOf = new Map(real.map((e, i) => [e, ex.raw?.events?.[i]]))
  const contentAt = new Map((ex.content ?? []).map(x => [x.ts, x]))
  return html`<div class="evlog">${ex.chain.map((e, i) => {
    if (e.event === 'gap') {
      const why = e.what === 'peer_steps' ? a.gapWhy.peer_steps : a.gapWhy.steps(e.level)
      return html`<div key=${`g${i}`} class="ev is-derived" style=${{ '--sev': 'var(--border-strong)' }}><span class="ev-t"> </span><span class="ev-d"></span>
        <span class="ev-l">${e.what === 'peer_steps' ? a.events.peer : a.events.here}</span>
        <span class="ev-n">${a.event.gap}<span class="der">${a.events.derived}</span></span>
        <span class="ev-p"><span class="kv"><i>what=</i>${e.what}</span><span class="muted ev-why">${why}</span></span><span></span></div>`
    }
    if (e.event === 'wait') {
      return html`<div key=${`w${i}`} class="ev is-derived sev-wait"><span class="ev-t">${a2Clock(e.since, true)}</span><span class="ev-d">${a.events.untilNow}</span>
        <span class="ev-l">${e.waiting_on === 'me' ? a.events.here : a.events.peer}</span>
        <span class="ev-n">${a.events.waitingSince(a2Dur(now - a2Ms(e.since), a))}<span class="der">${a.events.derived}</span></span>
        <span class="ev-p"><${A2WtChip} w=${e.waiting_on} a=${a} /></span><span></span></div>`
    }
    const sev = e.sev || 'info'
    const id = a2EvKey(k, e)
    const isOpen = open.has(id)
    const flat = []
    for (const [key, v] of Object.entries(e)) {
      if (key === 'local' && v && typeof v === 'object') for (const [lk, lv] of Object.entries(v)) flat.push([`local.${lk}`, lv])
      else flat.push([key, v])
    }
    const ct = a2CarriesWording(e) ? contentAt.get(e.ts) : null
    const raw = rawOf.get(e)
    return html`<div key=${id} class=${`ev sev-${sev === 'nr' ? 'info' : sev}${isOpen ? ' is-open' : ''}${hl === id ? ' is-hl' : ''}`} tabIndex="0" data-ev=${i}
        id=${`a2a-ev-${i}`} onClick=${() => toggle(id)} onKeyDown=${a2KeyAct(() => toggle(id))}>
      <span class="ev-t" title=${a2AbsTime(e.ts)}>${a2Clock(e.ts, true)}</span>
      <span class="ev-d" title=${a.events.deltaTip(a2Dur(e.delta_ms, a))}>${i === 0 ? a.events.start : `+${a2Cdur(e.delta_ms, a)}`}</span>
      <span class="ev-l">${e.where === 'peer' ? a.events.peer : a.events.here}</span>
      <span class="ev-n" title=${e.event}>${a.event[e.event] ?? e.event}</span>
      <span class="ev-p"><${A2Pills} e=${e} keys=${A2EV_KEYS} /></span>
      <span class="ev-x"><${A2Icon} name="chev" size=${14} /></span></div>
    ${isOpen ? html`<div class=${`ev-more sev-${sev === 'nr' ? 'info' : sev}`}>
      <div><div class="sub-h">${a.events.allFields} <span class="sub-h-note">${a.events.computed}</span></div>
        <dl class="fl">${flat.map(([key, v]) => html`<dt key=${`k${key}`}>${key}${A2DERIVED.has(key) ? html` <span title=${a.events.computedTip}>*</span>` : null}</dt>
          <dd key=${`v${key}`}>${v == null ? html`<span class="val nil">null</span>` : html`<span class="val">${String(v)}</span><${A2Cp} text=${String(v)} c=${c} a=${a} />`}</dd>`)}</dl></div>
      ${a2CarriesWording(e) ? html`<div><div class="sub-h">${a.events.wording}</div>${ct && ct.text != null
        ? html`<details class="ct" open><summary><span class="chev"><${A2Icon} name="chev" size=${14} /></span><b>${ct.role === 'question' ? a.events.question : a.events.answer}</b>
            <span class="ct-meta">${a.events.chars(a2Num(ct.length, a))}</span>${ct.truncated ? html`<span class="trunc">${a.events.truncatedTo(a2Num(ct.text.length, a))}</span>` : html`<span class="ct-meta">${a.events.complete}</span>`}
            <span class="ct-copy"><${A2Cp} text=${ct.text} label=${a.copyText} cls="solo" c=${c} a=${a} /></span></summary><div class="ct-body">${ct.text}</div></details>`
        : html`<p class="ct-none">${a.events.notRecorded(e.level ?? r.recorded_level)}</p>`}</div>` : null}
      ${raw ? html`<div><div class="sub-h">${a.events.line} <${A2Cp} text=${raw} label=${a.copyLine} cls="solo" c=${c} a=${a} /></div><pre class="rawline mono">${raw}</pre></div>` : null}
    </div>` : null}`
  })}</div>`
}

function A2RawLines({ ex, a, c }) {
  const ev = ex.raw?.events ?? [], ct = ex.raw?.content ?? []
  return html`<div class="raw-grid">
    <div><div class="sub-h">${a.events.rawEvents} <span class="pbadge is-quiet">${ev.length}</span> <${A2Cp} text=${ev.join('\n')} label=${a.copyAll} cls="solo" c=${c} a=${a} /></div>
      <pre class="rawall mono">${ev.map((l, i) => html`<span key=${i}>${l}</span>`)}</pre></div>
    ${ct.length ? html`<div><div class="sub-h">${a.events.rawContent} <span class="pbadge is-quiet">${ct.length}</span> <${A2Cp} text=${ct.join('\n')} label=${a.copyAll} cls="solo" c=${c} a=${a} /></div>
      <pre class="rawall mono">${ct.map((l, i) => html`<span key=${i}>${l}</span>`)}</pre></div>` : html`<p class="ct-none">${a.events.noContent(ex.row.recorded_level)}</p>`}
  </div>`
}

// ---------------------------------------------------------------- the detail
function A2Detail({ k, exState, open, toggle, hl, raw, setRaw, onMark, close, select, a, c, now, tipOn }) {
  if (!k || !exState) return html`<div class="d-empty"><b>${a.detail.pick}</b><span>${a.detail.pickBody}</span></div>`
  if (exState.status === 'loading' && !exState.data) return html`<div class="d-empty"><span>${a.loading}</span></div>`
  if (exState.status !== 'ok' || !exState.data) return html`<div class="d-empty"><b>${exState.error ?? a.failed}</b></div>`
  const ex = exState.data
  const r = ex.row
  const isOpen = r.waiting_on !== 'none'
  const f = a.detail.facts
  const facts = [[f.duration, isOpen ? f.openSince(a2Dur(now - a2Ms(r.opened), a)) : (ex.total_ms ? a2Dur(ex.total_ms, a) : f.oneEvent)],
    [f.opened, a2Clock(r.opened), a2AbsTime(r.opened)]]
  if (r.last_change !== r.opened) facts.push([f.last, a2Clock(r.last_change), a2AbsTime(r.last_change)])
  if (r.reason) facts.push([f.reason, r.reason])
  if (r.session) facts.push([f.session, r.session])
  if (r.agent) facts.push([f.agent, `agents/${r.agent}`])
  if (ex.tokens != null) facts.push([f.tokens, a2Num(ex.tokens, a)])
  if (r.count) facts.push([f.refusals, f.refusalsN(r.count)])
  facts.push([f.recorded, f.level(r.recorded_level)])
  const ids = [['message', r.message_id], ['task', r.task_id], ['context', r.context_id], ['trace', r.trace_id]]
  if (!r.task_id && !r.message_id) ids.unshift(['ref', r.id])
  const L = a.trace.legend
  return html`<div class="d-head">
      <div class="d-top">
        <button type="button" class="btn btn-secondary btn-xs back" onClick=${close}><${A2Icon} name="back" size=${14} /><span class="btn-label">${a.detail.back}</span></button>
        <${A2Dir} d=${r.direction} a=${a} /><h3 class="d-title">${a2TitleOf(r, a)}</h3><${A2StChip} r=${r} a=${a} /><${A2WtChip} w=${r.waiting_on} a=${a} /><${A2Ep} v=${r.error} />
        <button type="button" class="btn btn-ghost btn-xs x-close" title=${a.detail.close} aria-label=${a.detail.close} onClick=${close}><${A2Icon} name="x" size=${14} /></button>
      </div>
      <dl class="facts">${facts.map(([x, y, title]) => html`<div key=${x}><dt>${x}</dt><dd title=${title}>${y}</dd></div>`)}</dl>
      <div class="ids">${ids.filter(x => x[1]).map(([n, v]) => html`<span key=${n} class="idc" title=${v}><span class="k">${n}</span><span class="v">${a2ShortId(v)}</span><${A2Cp} text=${v} c=${c} a=${a} /></span>`)}</div>
      ${ex.also?.length ? html`<div class="also">${a.detail.also} ${ex.also.map(o => html`<button key=${`${o.direction}:${o.id}`} type="button" class="btn-link"
        onClick=${() => select(`${o.direction}:${o.id}`)}>${a.detail.alsoItem(o.direction === 'in' ? a.inbound : a.outbound, o.short_id ?? o.id, a.state[o.state] ?? o.state ?? '')}</button>`)}<span>${a.detail.alsoNote}</span></div>` : null}
    </div>
    <section class="d-sec" aria-label=${a.trace.title}>
      <div class="d-sec-head"><h4 class="sec-title">${a.trace.title}</h4>
        <div class="legend">
          <span><i class="lg lg-bar tk-on-surface-muted"></i>${L.step}</span>
          <span><i class="lg-dot tk-on-surface-muted"></i>${L.event}</span>
          <span><i class="lg wf-wait tk-warning"></i>${L.me}</span>
          <span><i class="lg wf-wait w-peer tk-secondary"></i>${L.peer}</span>
          <span><i class="lg wf-wait tk-on-surface-muted"></i>${L.machine}</span>
          <span><i class="lg wf-nr"></i>${L.nr}</span>
        </div></div>
      <${A2Waterfall} key=${k} ex=${ex} a=${a} tipOn=${tipOn} onMark=${onMark} />
    </section>
    <section class="d-sec" aria-label=${a.events.title}>
      <div class="d-sec-head"><h4 class="sec-title">${a.events.title} <span class="pbadge">${ex.chain.filter(e => e.ts).length}</span></h4>
        <button type="button" class=${`toggle${raw ? ' is-on' : ''}`} aria-pressed=${String(raw)} onClick=${() => setRaw(!raw)}><span class="bx">${raw ? html`<${A2Icon} name="check" size=${10} sw=${3} />` : null}</span>${a.events.raw}</button></div>
      ${raw ? html`<${A2RawLines} ex=${ex} a=${a} c=${c} />` : html`<${A2Events} k=${k} ex=${ex} open=${open} toggle=${toggle} hl=${hl} a=${a} c=${c} now=${now} />`}
    </section>`
}

// ---------------------------------------------------------------- A2Health
function A2Spark({ card, days, max, a, tipOn }) {
  const W = 140, H = 34, n = days.length, gap = 4, bw = Math.min(14, (W - gap * (n - 1)) / n)
  const total = bw * n + gap * (n - 1), x0 = (W - total) / 2
  return html`<svg viewBox=${`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img" aria-label=${a.health.sparkLabel}>${days.map((dk, i) => {
    const v = card.vol[i] ?? 0, x = x0 + i * (bw + gap), h = v ? Math.max(3, (v / max) * (H - 5)) : 0
    const d = new Date(`${dk}T12:00:00`)
    return html`<g key=${dk}><rect class="hit" x=${x - 1} y="0" width=${bw + 2} height=${H}
        ...${tipOn({ title: `${a.list.weekdays[d.getDay()]} ${a2Pad2(d.getDate())}.${a2Pad2(d.getMonth() + 1)}.`, value: a.health.sparkValue(v), note: i === n - 1 ? a.health.today : '' })} />
      ${v ? html`<rect class=${`b${i === n - 1 ? ' now' : ''}`} x=${x} y=${H - 1 - h} width=${bw} height=${h} rx="2" />` : null}</g>`
  })}<rect class="z" x=${x0} y=${H - 1} width=${total} height="1" /></svg>`
}

function A2Health({ data, mode, setMode, a, tipOn }) {
  const hc = data.health_cards ?? { cards: [], days: [], max: 1 }
  const head = html`<div class="h-head"><h3 class="sec-title">${a.health.title}</h3><span class="muted small">${a.health.scope}</span>
    <div class="seg tight" role="group" aria-label=${a.health.modeLabel}>${['cards', 'table'].map(v => html`<button type="button" key=${v}
      class=${`seg-btn${mode === v ? ' is-on' : ''}`} aria-pressed=${String(mode === v)} onClick=${() => setMode(v)}>${a.health[v]}</button>`)}</div></div>`
  if (!hc.cards.length) return html`<section class="panel panel-pad">${head}<div class="empty-big"><b>${a.health.empty}</b></div></section>`
  if (mode === 'table') {
    const C = a.health.cols
    return html`<section class="panel panel-pad">${head}<div class="table-wrap"><table class="tbl"><thead><tr><th>${C.day}</th><th>${C.peer}</th>
      ${['out', 'in', 'completed', 'errors', 'refused', 'open', 'accept', 'turn', 'tokens'].map(x => html`<th key=${x} class="a2Num">${C[x]}</th>`)}<th>${C.level}</th></tr></thead>
      <tbody>${(data.health?.rows ?? []).map(x => html`<tr key=${`${x.peer}${x.day}`}><td class="tnum">${x.day.split('-').reverse().join('.')}</td><td class="nowrap">${a2PeerName(x.peer, a)}</td>
        <td class="a2Num">${x.out}</td><td class="a2Num">${x.in}</td><td class="a2Num">${x.completed}</td><td class="a2Num">${x.errors}</td><td class="a2Num">${x.refused ?? 0}</td>
        <td class="a2Num">${x.open}</td><td class="a2Num">${a2Dur(x.median_accept_ms, a)}</td><td class="a2Num">${a2Dur(x.median_turn_ms, a)}</td><td class="a2Num">${x.tokens ? a2Num(x.tokens, a) : ''}</td>
        <td class="muted small">${(x.recorded_levels ?? []).join(', ')}${x.level_now && !(x.recorded_levels ?? []).includes(x.level_now) ? a.health.now(x.level_now) : ''}</td></tr>`)}</tbody></table></div>
      <p class="h-note">${a.health.tableNote}</p></section>`
  }
  const M = a.health.m
  const metric = (label, value, na = false) => html`<div key=${label}><dt>${label}</dt><dd class=${na ? 'na' : 'tnum'}>${value}</dd></div>`
  return html`<section class="panel panel-pad">${head}<div class="hcards">${hc.cards.map(cd => html`<article key=${cd.peer ?? '?'} class=${`hc${cd.loud ? ` is-loud tk-${cd.loud}` : ''}`}>
      <div class="hc-top"><${A2PeerBadge} p=${cd.peer} /><b>${a2PeerName(cd.peer, a)}</b><span class="chip" title=${a.health.levelChip(cd.level_now ?? '')}>${cd.levels.join(', ') || 'off'}${cd.level_now && cd.levels.length && !cd.levels.includes(cd.level_now) ? a.health.now(cd.level_now) : ''}</span></div>
      ${cd.badges.length ? html`<div class="hc-badges">${cd.badges.map(b => html`<span key=${b.kind} class=${`hb ${b.kind === 'me' ? 'tk-warning' : 'tk-danger'}`}><${A2Icon} name=${b.kind === 'me' ? 'me' : 'failed'} size=${11} sw=${2.25} />${b.kind === 'errors' ? a.health.badge.errors(b.n, b.of) : a.health.badge[b.kind](b.n)}</span>`)}</div>` : null}
      <dl class="hc-m">
        ${metric(M.answered, `${Math.round((cd.completed / cd.n) * 100)} %`)}
        ${cd.answer_ms != null ? metric(M.answer, a2Dur(cd.answer_ms, a)) : metric(M.answer, M.none, true)}
        ${metric(M.errors, String(cd.errors))}
        ${metric(M.refused, String(cd.refused))}
        ${cd.tokens ? metric(M.tokens, a2Num(cd.tokens, a)) : metric(M.tokens, M.noneHere, true)}
        ${cd.out ? (cd.accept_ms != null ? metric(M.accept, a2Dur(cd.accept_ms, a)) : metric(M.accept, M.acceptNone, true))
          : (cd.turn_ms != null ? metric(M.turn, a2Dur(cd.turn_ms, a)) : metric(M.turn, M.turnNone, true))}
      </dl>
      <div class="hc-spark"><${A2Spark} card=${cd} days=${hc.days} max=${hc.max} a=${a} tipOn=${tipOn} /><span class="cap"><b>${cd.n}</b> ${a.health.inWindow}<br />${a.health.outIn(cd.out, cd.in)}</span></div>
    </article>`)}</div><p class="h-note">${a.health.note}</p></section>`
}

// ---------------------------------------------------------------- the page
function a2ReadUrl() {
  try { return new URLSearchParams(globalThis.location?.search ?? '') } catch { return new URLSearchParams('') }
}
function a2WriteUrl(patch) {
  try {
    const q = a2ReadUrl()
    for (const [k, v] of Object.entries(patch)) { if (v) q.set(k, v); else q.delete(k) }
    const s = q.toString()
    globalThis.history?.replaceState?.(null, '', `${globalThis.location?.pathname ?? '/'}${s ? `?${s}` : ''}`)
  } catch { /* the address is a convenience */ }
}

export function A2ATrafficPage({ s, c }) {
  const t = T()
  const a = t.a2a
  const st = s.a2a ?? { status: 'idle', hours: 48, peer: '' }
  const data = st.data
  const now = s.now || Date.now()
  const [view, setViewRaw] = useState(() => (['overview', 'log', 'health'].includes(a2ReadUrl().get('view')) ? a2ReadUrl().get('view') : 'overview'))
  const [seg, setSeg] = useState('all')
  const [onlyMe, setOnlyMe] = useState(false)
  // the exchange the store still holds (back on the tab) stays open
  const [sel, setSel] = useState(() => (st.exchange?.id ? `${st.exchange.direction}:${st.exchange.id}` : null))
  const [drawer, setDrawer] = useState(false)
  const [open, setOpen] = useState(() => new Set())
  const [hl, setHl] = useState(null)
  const [raw, setRaw] = useState(false)
  const [logDir, setLogDir] = useState('all')
  const [types, setTypes] = useState(() => new Set())
  const [q, setQ] = useState('')
  const [healthMode, setHealthMode] = useState('cards')
  const [, setTick] = useState(0)
  const booted = useRef(false)
  const viewKeys = useRoving()
  const [tipOn, tipEl] = a2UseTip()

  useEffect(() => { c.loadA2A({ hours: st.hours, peer: st.peer }) }, [s.model?.seq ?? 0])
  useEffect(() => {
    const on = () => setTick(n => n + 1)
    globalThis.addEventListener?.('resize', on)
    return () => globalThis.removeEventListener?.('resize', on)
  }, [])

  const loadLog = (patch = {}) => {
    const f = { dir: logDir, types, q, ...patch }
    c.loadA2ALog({ hours: st.hours, peer: st.peer, direction: f.dir === 'all' ? '' : f.dir, events: [...f.types].join(','), q: f.q })
  }
  const setView = v => { setViewRaw(v); a2WriteUrl({ view: v === 'overview' ? '' : v }); if (v === 'log') loadLog() }
  const select = (k, opts = {}) => {
    if (!k || !k.includes(':')) return
    const [dir, id] = a2SplitKey(k)
    setSel(k)
    setRaw(false)
    if (a2IsNarrow()) setDrawer(true)
    if (opts.hl) { setHl(opts.hl); setOpen(prev => new Set([...prev, opts.hl])) }
    c.openA2AExchange(id, dir)
    a2WriteUrl({ sel: k })
  }
  const close = () => {
    if (a2IsNarrow()) { setDrawer(false); return }
    setSel(null); setHl(null); c.closeA2AExchange(); a2WriteUrl({ sel: '' })
  }
  useEffect(() => {
    if (booted.current || !data) return
    booted.current = true
    const fromUrl = a2ReadUrl().get('sel')
    if (fromUrl) select(fromUrl)
    else if (!sel && !a2IsNarrow() && data.needs?.[0]) select(data.needs[0].key)
    if (view === 'log') loadLog()
  }, [data])

  const toggle = id => setOpen(prev => { const next = new Set(prev); if (next.has(id)) next.delete(id); else next.add(id); return next })
  const exState = st.exchange && sel && `${st.exchange.direction}:${st.exchange.id}` === sel ? st.exchange : (sel ? st.exchange : null)
  const onMark = i => {
    const e = exState?.data?.chain?.[i]
    if (!e) return
    const id = a2EvKey(sel, e)
    setRaw(false); setHl(id); setOpen(prev => new Set([...prev, id]))
    setTimeout(() => { try { globalThis.document?.getElementById?.(`a2a-ev-${i}`)?.scrollIntoView?.({ block: 'center', behavior: 'smooth' }) } catch { /* layout only */ } }, 0)
  }
  const onKpi = id => {
    if (id === 'open') { setSeg('open'); setOnlyMe(false); setView('overview') }
    if (id === 'me') { setOnlyMe(true); setSeg('all'); setView('overview') }
    if (id === 'err') { const next = new Set(A2ERR_TYPES); setTypes(next); setViewRaw('log'); a2WriteUrl({ view: 'log' }); loadLog({ types: next }) }
    if (id === 'med' || id === 'tok') setView('health')
  }
  const toggleType = ty => { const next = new Set(types); if (next.has(ty)) next.delete(ty); else next.add(ty); setTypes(next); loadLog({ types: next }) }

  const rows = (data?.overview?.rows ?? []).filter(r => !onlyMe || r.waiting_on === 'me')
  const counts = { all: rows.length, ...Object.fromEntries(A2SEGS.slice(1).map(id => [id, rows.filter(r => (r.tabs ?? []).includes(id)).length])) }
  const peers = data?.peers ?? []
  const narrowNow = a2IsNarrow()
  const master = view === 'log'
    ? html`<${A2Log} lg=${st.log} sel=${sel} hl=${hl} logDir=${logDir} setLogDir=${v => { setLogDir(v); loadLog({ dir: v }) }} types=${types} toggleType=${toggleType}
        clearTypes=${() => { setTypes(new Set()); loadLog({ types: new Set() }) }} q=${q} setQ=${setQ} onSearch=${v => loadLog({ q: v })}
        onPick=${(k, e) => select(k, { hl: a2EvKey(k, e) })} a=${a} tipOn=${tipOn} />`
    : html`<${A2List} rows=${rows} counts=${counts} seg=${seg} setSeg=${setSeg} sel=${sel} select=${select} a=${a} now=${now} />`
  const md = ['a2md', view === 'log' ? 'is-log' : '', sel ? 'has-sel' : '', drawer && narrowNow ? 'drawer' : ''].filter(Boolean).join(' ')
  return html`<div class="col col-page a2t" onKeyDown=${e => { if (e.key === 'Escape' && drawer) setDrawer(false) }}>
    <${FolderBar} s=${s} c=${c} />
    <header class="page-head"><h2 class="detail-title">${a.title}</h2>
      ${data ? html`<span class="muted small">${a.levelLine(data.overview.level, data.overview.share)}</span>` : null}
      <div class="seg a2-views" role="tablist" aria-label=${a.viewLabel} ref=${viewKeys.ref} onKeyDown=${viewKeys.onKeyDown}>${['overview', 'log', 'health'].map(v => html`<button
        type="button" role="tab" key=${v} class=${`seg-btn${view === v ? ' is-on' : ''}`} aria-selected=${String(view === v)} onClick=${() => setView(v)}>${a.views[v]}</button>`)}</div></header>
    ${!data ? html`<div class="panel panel-pad"><p class="muted">${st.status === 'error' ? st.error ?? a.failed : a.loading}</p></div>` : html`
    <${A2Needs} needs=${data.needs ?? []} sel=${sel} a=${a} c=${c} select=${select} now=${now} />
    <${A2Kpis} k=${data.kpis} a=${a} onPick=${onKpi} />
    <div class="a2a-filters">
      <div class="chip-pick" role="group" aria-label=${a.filters.hoursLabel}>${A2HOURS.map(h => html`<button type="button" key=${h} data-hours=${String(h)}
        class=${`fchip${st.hours === h ? ' is-on' : ''}`} aria-pressed=${String(st.hours === h)} onClick=${() => c.loadA2A({ hours: h, peer: st.peer })}>${a.filters.hours(h)}</button>`)}</div>
      <label class="a2a-peer"><span class="label-caps">${a.filters.peer}</span>
        <select class="input input-sm" value=${st.peer} onChange=${e => c.loadA2A({ hours: st.hours, peer: e.currentTarget.value })}>
          <option value="">${a.filters.allPeers}</option>${peers.map(p => html`<option key=${p} value=${p}>${p}</option>`)}</select></label>
      ${view === 'overview' ? html`<button type="button" class=${`toggle${onlyMe ? ' is-on' : ''}`} aria-pressed=${String(onlyMe)} onClick=${() => setOnlyMe(!onlyMe)}>
        <span class="bx">${onlyMe ? html`<${A2Icon} name="check" size=${10} sw=${3} />` : null}</span>${a.filters.onlyMe}</button>` : null}
      <button type="button" class="btn btn-ghost btn-xs" title=${a.filters.reload} onClick=${() => { c.loadA2A({ hours: st.hours, peer: st.peer }); if (view === 'log') loadLog() }}>
        <${A2Icon} name="reload" size=${14} /><span class="btn-label hide-760">${a.filters.reload}</span></button>
    </div>
    ${view === 'health' ? html`<${A2Health} data=${data} mode=${healthMode} setMode=${setHealthMode} a=${a} tipOn=${tipOn} />` : html`<div class=${md}>${master}
      <div class="scrim" onClick=${() => setDrawer(false)}></div>
      <section class="panel det" aria-label=${a.views.overview}>
        <${A2Detail} k=${sel} exState=${exState} open=${open} toggle=${toggle} hl=${hl} raw=${raw} setRaw=${setRaw} onMark=${onMark} close=${close} select=${select}
          a=${a} c=${c} now=${now} tipOn=${tipOn} /></section></div>`}`}
    ${tipEl}
  </div>`
}
