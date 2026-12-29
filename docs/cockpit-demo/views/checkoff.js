// SPDX-License-Identifier: MIT
// The cockpit, a command section drawn as a check-off block (profile `view: checkoff`): a handful of points with a
// suggested answer each, gone through together and booked by one button (ctl.checkoffBook, one row_action per point).
// A title opens the facts, Record the whole record in place of the block, Leave out keeps a point open for later.
// Answers live in this browser until they are booked, so a look elsewhere loses none. The pure part is checkoff.js.
// The rules every component keeps stand at the head of components.js.

import { html, useEffect, useState } from '../vendor/htm-preact-3.1.1.module.js'
import { coAnswer, coAsks, coDoes, coText, coParse, coPicks, coPoints, coRest, coSum, soloPoint } from '../logic.js'
import { T } from '../text.js'
import { PointView, useSoloLoad } from './flowpoint.js'
import { ChatThread } from './chat.js'
import { Btn, Empty } from './parts.js'
import { Prose } from './prose.js'
import { TbRecord } from './taskboard.js'

const EMPTY = { answers: {}, skip: [], texts: {}, convs: {} }
const OWN_MAX = 500
const coMap = v => (v && typeof v === 'object' && !Array.isArray(v) ? v : {})

function readState(key) {
  try {
    const v = JSON.parse(globalThis.localStorage?.getItem(key) ?? 'null')
    return v && typeof v.answers === 'object' && v.answers && Array.isArray(v.skip) ? { answers: v.answers, skip: v.skip, texts: coMap(v.texts), convs: coMap(v.convs) } : EMPTY
  } catch {
    return EMPTY
  }
}

function writeState(key, v) {
  try {
    globalThis.localStorage?.setItem(key, JSON.stringify(v))
  } catch { /* a private window: kept for this visit only */ }
}

/** One file of a task's or stream's folder, read in place of the block */
function FileRecord({ record, c }) {
  const t = T().checkoff
  const [got, setGot] = useState(null)
  useEffect(() => {
    let on = true
    Promise.resolve(c.taskFile(record.id, record.file, null)).then(res => { if (on) setGot(res?.ok ? res.data : { failed: true }) })
    return () => { on = false }
  }, [record.id, record.file])
  if (!got || got.failed) return html`<p class="muted" role="status">${got ? t.recordFailed : t.recordLoading}</p>`
  // the front matter is data for scripts, shown as it stands; the rest as text
  const m = /^(?:#[^\n]*\n)*---\n([\s\S]*?)\n---\n/.exec(got.text ?? '')
  return html`<div class="panel panel-pad co-file"><${Prose} text=${m ? got.text.slice(m[0].length) : got.text ?? ''} />
    ${m ? html`<pre class="pre small">${m[1]}</pre>` : null}</div>`
}

/** An inbox item's record: its point as Work shows it, read from its file where no row names it */
function InboxRecord({ id, s, c }) {
  const t = T().checkoff
  const solo = { key: `inbox:${id}`, file: null }
  const entry = useSoloLoad(solo, s, c)
  const x = soloPoint(s, solo)
  if (!x) return html`<p class="muted" role="status">${entry?.status === 'error' ? t.recordFailed : t.recordLoading}</p>`
  return html`<section class="flow-main is-point"><${PointView} x=${x} back=${{ word: t.back, icon: 'back', onClick: c.back }} theme=${t.theme} s=${s} c=${c.ctl} /></section>`
}

function Record({ record, s, c, onBack }) {
  const t = T().checkoff
  useEffect(() => {
    globalThis.scrollTo?.(0, 0)
    // a wide page scrolls in a box of its own: then the record's head is still above it
    const el = globalThis.document?.querySelector?.('.tb-record')
    if (el?.getBoundingClientRect?.().top < 0) el.scrollIntoView({ block: 'start' })
  }, [record.id, record.file])
  if (record.kind === 'task') return html`<${TbRecord} slug=${record.id} s=${s} c=${c} onBack=${onBack} backWord=${t.back} />`
  if (record.kind === 'inbox') {
    return html`<div class="flow tb-record"><${InboxRecord} id=${record.id} s=${s} c=${{ loadInbox: c.loadInbox, loadTask: c.loadTask, back: onBack, ctl: c }} /></div>`
  }
  return html`<div class="flow tb-record"><header class="flow-main-head">
    <${Btn} size="sm" variant="secondary" icon="back" cls="flow-back" onClick=${onBack}>${t.back}<//></header>
    <${FileRecord} record=${record} c=${c} /></div>`
}

/** The open point's chat bar, one line and one button: a question is answered right above it (it only reads, and the
 *  next question goes on in the same chat), anything else becomes the point's answer in the person's own words */
function ChatBar({ p, s, c, busy, conv, own, onText, onConv }) {
  const t = T().checkoff
  const [text, setText] = useState('')
  const chat = (s.quick?.convs ?? []).find(x => x.id === conv) ?? null
  const asking = !!s.ui.busy[`checkoff:${p.id}`] || !!chat?.running
  const ask = async q => {
    if (!q || asking) return false
    const context = [p.title, p.why, ...p.facts.map(f => `${f.label}: ${f.text}`), p.record ? `${p.record.kind}: ${p.record.id}${p.record.file ? `/${p.record.file}` : ''}` : ''].filter(Boolean).join('\n').slice(0, 6000)
    const id = await c.checkoffAsk(p.id, q, { conv: chat?.id ?? null, context, task: p.record?.kind === 'task' ? p.record.id : null })
    if (id) onConv(id)
    return !!id
  }
  const send = async () => {
    const v = text.trim()
    if (!v || busy) return
    if (p.own && (!p.ask || !coAsks(v, t.words))) { onText(v); setText('') } else if (await ask(v)) setText('')
  }
  if (!p.own && !p.ask) return null
  const last = chat?.turns?.at(-1)?.q
  return html`<div class="co-own">
    ${chat ? html`<div class="co-chat" data-conv=${chat.id}><${ChatThread} s=${s} c=${c} conv=${chat} />
      <span class="btn-row">${p.own && last && last.length <= OWN_MAX && last !== own ? html`<button type="button" class="btn-link small" disabled=${busy} onClick=${() => onText(last)}>${t.toAnswer}</button>` : null}
        <button type="button" class="btn-link small muted" onClick=${() => c.openAsk(chat.id)}>${t.bigChat}</button></span></div>` : null}
    ${own ? html`<p class="co-words">„${own}“ ${p.ask ? html`<button type="button" class="btn-link small" disabled=${busy || asking}
        onClick=${async () => { if (await ask(own)) onText('') }}>${t.toAsk}</button> ` : null}<button type="button" class="btn-link small" disabled=${busy} onClick=${() => onText('')}>${t.ownOff}</button></p>` : null}
    <form class="co-say" onSubmit=${e => { e.preventDefault(); send() }}>
      <input id=${`co-bar-${p.index}`} type="text" value=${text} maxlength=${OWN_MAX} placeholder=${t.own} aria-label=${`${t.own}: ${p.title}`} disabled=${busy} onInput=${e => setText(e.target.value)} />
      <${Btn} icon="send" disabled=${busy || !text.trim()} busy=${asking} onClick=${send}>${t.send}<//>
    </form></div>`
}

function Point({ p, n, s, c, state, open, busy, onOpen, onAnswer, onSkip, onRecord, onText, onConv }) {
  const t = T().checkoff
  const out = state.skip.includes(p.id)
  const picked = coAnswer(p, state)
  const own = coText(p, state)
  const does = out ? '' : coDoes(p, state)
  return html`<li class=${`co-point${out ? ' is-out' : ''}`}>
    <span class="co-n mono" aria-hidden="true">${n}</span>
    <div class="co-text">
      <button type="button" class="co-title" aria-expanded=${String(open)} title=${t.more} onClick=${onOpen}>
        <span aria-hidden="true">${open ? '▾' : '▸'}</span> ${p.title}</button>
      <span class="co-why">${p.why}</span>
      ${open && p.facts.length ? html`<dl class="co-facts">${p.facts.map(f => html`<dt class="label-caps">${f.label}</dt><dd>${f.text}</dd>`)}</dl>` : null}
      ${own && !open ? html`<span class="co-words">„${own}“</span>` : null}
      ${open ? html`<${ChatBar} p=${p} s=${s} c=${c} busy=${busy} conv=${state.convs?.[p.id] ?? null} own=${own} onText=${onText} onConv=${onConv} />` : null}
    </div>
    <div class="co-acts">
      <span class="co-answers" role="group" aria-label=${t.answers(p.title)}>${p.steps.map(a => html`<button type="button" key=${a.id}
        class=${`co-answer${!out && picked === a.id ? ' is-on' : ''}`} aria-pressed=${String(!out && picked === a.id)} disabled=${busy || out} title=${a.does}
        onClick=${() => onAnswer(a.id)}>${a.label}</button>`)}
        ${p.own ? html`<button type="button" class=${`co-answer${!out && own ? ' is-on' : ''}`} aria-pressed=${String(!out && !!own)} disabled=${busy || out} title=${p.own.does}
          onClick=${() => { if (!open) onOpen(); setTimeout(() => globalThis.document?.getElementById?.(`co-bar-${p.index}`)?.focus?.(), 60) }}>${p.own.label}</button>` : null}</span>
      ${does ? html`<span class="co-does" role="status">${does}</span>` : null}
      <span class="btn-row">
        ${p.record ? html`<${Btn} size="xs" variant="ghost" onClick=${onRecord}>${t.record}<//>` : null}
        <${Btn} size="xs" variant="ghost" disabled=${busy} pressed=${out} title=${t.skipTitle} onClick=${onSkip}>${out ? t.unskip : t.skip}<//>
      </span>
    </div>
  </li>`
}

/** One line under the block: what is open and not in it, and how much of that is due soon; a click unfolds the list,
 *  a title there opens its record. Only where no work tab shows it (cockpit.work_tab: false) */
function Rest({ points, s, onRecord }) {
  const t = T().checkoff
  const key = 'cockpit.checkoff.rest'
  const [open, setOpen] = useState(() => { try { return globalThis.localStorage?.getItem(key) === '1' } catch { return false } })
  const rest = coRest(s.model, points, s.now || Date.now())
  if (!rest.n) return null
  const flip = () => { try { globalThis.localStorage?.setItem(key, open ? '0' : '1') } catch { /* this visit only */ } setOpen(!open) }
  return html`<section class="co-rest" aria-label=${t.restShow}>
    <p class="co-rest-head"><span class="muted">${t.rest(rest.n, rest.soon)}</span>
      <button type="button" class="btn btn-secondary btn-sm co-rest-toggle" aria-expanded=${String(open)} onClick=${flip}><span class="btn-label">${open ? t.restHide : t.restShow}</span></button></p>
    ${open ? html`${rest.groups.map(g => html`<h3 class="label-caps" key=${g.id}>${g.title ?? T().flow.buckets.defaults[g.id]?.title ?? t.restOther} <span class="mono">${g.rows.length}</span></h3>
      <ul class="co-rest-list">${g.rows.map(r => html`<li class="co-rest-row" key=${r.key}>
        ${r.record ? html`<button type="button" class="co-title" onClick=${() => onRecord(r.record)}>${r.title}</button>` : html`<span>${r.title}</span>`}
        ${r.why ? html`<span class="co-why">${r.why}</span>` : null}</li>`)}</ul>`)}
      ${rest.later || rest.list ? html`<p class="muted small">${t.restAside(rest.later, rest.list)}</p>` : null}` : null}
  </section>`
}

/** A `kind: command` section as a check-off block (PageSection, `view: checkoff`) */
export function CheckOff({ items, page, section, s, c }) {
  const t = T().checkoff
  const key = `cockpit.checkoff.${page.id}.${section.id}`
  const [state, setState] = useState(() => readState(key))
  const [open, setOpen] = useState([])
  const [record, setRecord] = useState(null)
  const [run, setRun] = useState(null)          // {at, of} while it books
  const [last, setLast] = useState(null)        // {n, failed, undo} of the last booking
  const [gone, setGone] = useState([])          // booked here, still in the rows until the section is read again
  const [say, setSay] = useState('')
  const [said, setSaid] = useState(null)
  const points = coPoints(items).filter(p => !gone.includes(p.id))
  // once the section no longer lists a booked row it is forgotten here, so the same row may come back later
  useEffect(() => { setGone(cur => (cur.some(id => !items.some(it => it.row_id === id)) ? cur.filter(id => items.some(it => it.row_id === id)) : cur)) }, [items])
  const picks = coPicks(points, state)
  // from the state as it is by then: two quick clicks both count
  const keep = change => setState(cur => { const v = change(cur); writeState(key, v); return v })
  const flip = (list, id) => (list.includes(id) ? list.filter(x => x !== id) : [...list, id])
  const book = async () => {
    setLast(null)
    setSaid(null)
    setRun({ at: 1, of: picks.length })
    const res = await c.checkoffBook(page.id, section.id, picks, at => setRun({ at, of: picks.length })) ?? { done: [], undo: [] }
    // what is booked is forgotten here; a point left out stays, and is an open one again. Written straight to the
    // browser first: the person may have gone to another page meanwhile, the booking goes on
    const cur = readState(key)
    const left = o => Object.fromEntries(Object.entries(o ?? {}).filter(([id]) => points.some(p => p.id === id) && !res.done.includes(id)))
    const next = { skip: [], answers: left(cur.answers), texts: left(cur.texts), convs: left(cur.convs) }
    writeState(key, next)
    setState(next)
    setGone(cur => [...cur, ...res.done])
    setOpen([])
    setRun(null)
    setLast({ n: res.done.length, failed: picks.length - res.done.length, undo: res.undo, said: res.said ?? [] })
  }
  const apply = () => {
    const got = coParse(say, points, t.words)
    setSaid(got.n ? { ok: true, n: got.n } : { ok: false })
    if (!got.n) return
    const named = [...Object.keys(got.answers), ...got.skip]
    keep(cur => ({ ...cur, texts: Object.fromEntries(Object.entries(cur.texts ?? {}).filter(([id]) => !got.answers[id])), answers: { ...cur.answers, ...got.answers }, skip: [...cur.skip.filter(id => !named.includes(id)), ...got.skip] }))
    setSay('')
  }
  if (record) return html`<${Record} record=${record} s=${s} c=${c} onBack=${() => setRecord(null)} />`
  const out = points.filter(p => state.skip.includes(p.id)).length
  const none = points.length - out - picks.length
  const suggested = points.filter(p => p.suggest).length
  const sum = [coSum(points, picks).map(x => `${x.n} × ${x.label}`).join(', '), out ? t.left(out) : '', none ? t.open(none) : ''].filter(Boolean).join(', ')
  return html`<div class="co">
    ${last ? html`<p class="co-last" role="status"><strong>${t.booked(last.n)}</strong>
      ${last.failed ? html`<span class="co-failed">${t.failed(last.failed)}</span>` : null}
      ${last.undo.length ? html`<${Btn} size="xs" onClick=${async () => { const u = last.undo; setLast(null); await c.checkoffUndo(u); setGone([]) }}>${t.undo}<//>` : null}
      ${last.said?.length ? html`<span class="co-said">${t.understood}: ${last.said.join(' ')}</span>` : null}</p>` : null}
    ${points.length ? html`<p class="muted">${suggested === points.length ? t.hint : suggested ? t.hintSome : t.hintNone}</p>
      <ol class="co-list">${points.map((p, i) => html`<${Point} key=${p.id} p=${p} n=${i + 1} s=${s} c=${c} state=${state} open=${open.includes(p.id)} busy=${!!run}
        onOpen=${() => setOpen(flip(open, p.id))} onRecord=${() => setRecord(p.record)}
        onAnswer=${id => keep(cur => ({ ...cur, answers: { ...cur.answers, [p.id]: id }, texts: { ...cur.texts, [p.id]: '' } }))}
        onText=${v => keep(cur => ({ ...cur, texts: { ...cur.texts, [p.id]: v } }))} onConv=${id => keep(cur => ({ ...cur, convs: { ...cur.convs, [p.id]: id } }))}
        onSkip=${() => keep(cur => ({ ...cur, skip: flip(cur.skip, p.id) }))} />`)}</ol>
      <div class="co-foot">
        <${Btn} variant="primary" cls="co-book" busy=${!!run} disabled=${!picks.length} onClick=${book}>${run ? t.booking(run.at, run.of)
          : picks.length ? t.book(picks.length, picks.length === points.length) : t.nothing}<//>
        <span class="muted">${run ? t.goesOn : sum}</span>
      </div>
      <form class="co-say" onSubmit=${e => { e.preventDefault(); apply() }}>
        <input type="text" value=${say} placeholder=${t.say} aria-label=${t.sayLabel} disabled=${!!run} onInput=${e => setSay(e.target.value)} />
        <${Btn} onClick=${apply} disabled=${!!run || !say.trim()}>${t.apply}<//>
      </form>
      ${said ? html`<p class="muted small" role="status">${said.ok ? t.said(said.n) : t.unsaid}</p>` : null}`
      : html`<${Empty}>${section.empty || T().empty}<//>`}
    ${s.work?.tab === false && (page.sections ?? []).filter(x => x.view === 'checkoff').at(-1)?.id === section.id
      ? html`<${Rest} points=${points} s=${s} onRecord=${setRecord} />` : null}
  </div>`
}
