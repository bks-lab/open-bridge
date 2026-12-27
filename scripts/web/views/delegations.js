// SPDX-License-Identifier: MIT
// The cockpit, the page "Projects". On top what waits for the person, one question at a time (it stays until the
// person moves on), then what contradicts itself. Below in three bands: now (projects as cards, and work the server
// recognised without a project), resting and finished (a row each, closed with one click, taken back in its place).
// The server put it together (delegations.py, GET /api/delegations), the band included; nothing is worked out here but
// where the lines of the flow run. An answer goes through the verbs every inbox item has.
// Styles: delegations.css under .dlg.

import { html, useEffect, useLayoutEffect, useRef, useState } from '../vendor/htm-preact-3.1.1.module.js'
import { T, language } from '../text.js'
import { areaKey, canTab, duration, formatDay, isoDate, personOf, roundId } from '../logic.js'
import { Segmented } from './detail.js'
import { jumpToTab } from './home.js'
import { Drawer } from './overlays.js'
import { Btn, Dot, Icon, Spinner } from './parts.js'

// the marks of the states, 16 by 16; the word always stands beside them
const MARKS = {
  done: 'M8 1.8a6.2 6.2 0 1 0 0 12.4A6.2 6.2 0 0 0 8 1.8zM5.2 8.2l2 2 3.7-4.1',
  checking: 'M7 2.2a4.8 4.8 0 1 0 0 9.6 4.8 4.8 0 0 0 0-9.6zM10.5 10.5l3.4 3.4',
  building: 'M8 1.8a6.2 6.2 0 1 0 0 12.4A6.2 6.2 0 0 0 8 1.8z',
  open: 'M8 1.8a6.2 6.2 0 1 0 0 12.4A6.2 6.2 0 0 0 8 1.8z',
  decision: 'M8 1.6 14.4 8 8 14.4 1.6 8zM8 5.2v3.4M8 10.8v.1',
  answered: 'M2.5 3.2h11v7.6H7.4L4.6 13.4v-2.6H2.5zM5.4 7l1.8 1.7 3.4-3.4',
  stuck: 'M8 2 14.6 13.6H1.4zM8 6.2v3.6M8 11.8v.1',
  dropped: 'M4 4l8 8M12 4l-8 8',
}
const TWICE_MS = 800                            // a second click this soon belongs to the first one
const SHIFT_MS = 500                            // a button that moved this short ago is not what the person aimed at
const NAMED = 6                                 // so many are named, the rest is counted
const BAR = ['done', 'stuck', 'decision', 'answered', 'checking', 'building', 'open']

const Mark = ({ of }) => html`<svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.6"
  stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d=${MARKS[of]} stroke-dasharray=${of === 'open' ? '2.2 2.6' : undefined} />${of === 'building' ? html`<path d="M8 1.8a6.2 6.2 0 0 1 0 12.4z" fill="currentColor" stroke="none" />` : null}</svg>`
const State = ({ of }) => html`<span class=${`dlg-state is-${of}`}><${Mark} of=${of} />${T().delegations.state[of]}</span>`

/** What somebody else wrote (a title, a name, a description), kept from turning the text around it when it runs the other way */
const isolated = x => html`<bdi>${x}</bdi>`

/** A text of ours with {ids}, {title} and the like filled in by `put` */
function Said({ words, put }) {
  return words.split(/(\{\w+\})/).map((w, i) => html`<${Keep} key=${i}>${put[w.slice(1, -1)] ?? w}<//>`)
}
const Keep = ({ children }) => children
const bold = x => html`<b>${isolated(x)}</b>`
const Dots = ({ list }) => list.filter(Boolean).map((x, i) => html`<${Keep} key=${i}>${i ? ' · ' : ''}${x}<//>`)

const day = ms => formatDay(isoDate(ms), language())
const rowKey = el => { for (let n = el; n; n = n.parentNode) { const k = n.getAttribute?.('data-row'); if (k) return k } return null }
const within = (el, cls) => { for (let n = el; n; n = n.parentNode) if (` ${n.getAttribute?.('class') ?? ''} `.includes(` ${cls} `)) return true; return false }

/** What would stay open if this project were closed: [{kind, n, names}]. The server counts; what the page knows by name
 *  is named (its parts, their pull requests, the questions that wait). An inbox that did not answer is `unknown` */
export function staysOpen(card, questions = []) {
  const x = card.close
  if (!x) return []
  const names = { parts: card.parts.filter(p => !['done', 'dropped'].includes(p.state)).map(p => p.what), pulls: card.parts.filter(p => p.github === 'open').map(p => p.pr),
    items: questions.filter(q => q.card === card.key).map(q => q.summary), steps: [] }
  const some = kind => {
    const list = Array.isArray(x[kind]) ? x[kind] : null
    const n = list ? list.length : x[kind] ?? 0
    return n ? [{ kind, n, names: [...new Set((list?.every(y => typeof y === 'string') && ['steps', 'items'].includes(kind) ? list : names[kind]).filter(Boolean))].slice(0, n) }] : []
  }
  return [...some('parts'), ...some('steps'), ...(x.items === null ? [{ kind: 'unknown', n: 0, names: [] }] : some('items')), ...some('pulls')]
}

/** What the person did on this page, kept outside the rows, since a closed project leaves the list: `left` by key (a
 *  project's, or seen/<id>) is what stands in its place until the page is left, `sure` the one question that is open,
 *  `told` why something did not happen, `went` a project that goes on. Every click passes `stray` first */
function useSteps(data, c, root) {
  const [left, setLeft] = useState({})
  const [sure, setSure] = useState(null)
  const [told, setTold] = useState({})
  const [went, setWent] = useState({})
  const [skipped, setSkipped] = useState([])    // what "Close all" left out, by key
  const [open, setOpen] = useState({})          // opened rows and unfolded finished parts, by key
  const now = useRef({})                        // as last drawn, for what goes on after an answer
  now.current = { left, data }
  const sending = useRef(new Set())             // a second click before the page was drawn again
  const want = useRef(null)                     // where the focus goes after the next drawing: [attribute, value]
  const last = useRef({ at: 0 })
  const spots = useRef(new Map())               // where each group of buttons stood, and when it moved
  const changed = useRef(0)                     // when the open question got other words

  const at = globalThis.document?.activeElement
  const had = root.current?.contains?.(at) && at !== root.current && !within(at, 'drawer') ? { el: at, key: rowKey(at) } : null
  useLayoutEffect(() => {
    const el = root.current
    if (!el) return
    const all = sel => [...(el.querySelectorAll?.(sel) ?? [])]
    const seen = new Map()
    for (const x of all('[data-spot]')) {
      const key = x.getAttribute('data-spot')
      const was = spots.current.get(key)
      const spot = { x: 0, y: 0, at: was?.at ?? 0 }
      for (let n = x; n; n = n.offsetParent) { spot.x += n.offsetLeft ?? 0; spot.y += n.offsetTop ?? 0 }
      if (was && (was.x !== spot.x || was.y !== spot.y)) spot.at = Date.now()
      seen.set(key, spot)
    }
    spots.current = seen
    const find = (name, value) => all(`[${name}]`).find(x => x.getAttribute(name) === value)
    const to = want.current
    want.current = null
    if (to && find(...to)) { find(...to).focus?.(); return }
    // what had the focus is gone or was moved: it goes to its place, unless the person is elsewhere by now
    const is = document.activeElement
    if (!had || (is && is !== document.body)) return
    const place = el.contains(had.el) ? had.el : (had.key && (find('data-left', had.key) ?? find('data-head', had.key))) || find('data-head', 'page')
    place?.focus?.({ preventScroll: true })
  })

  // what is back on the list after it had left was taken back elsewhere; what left while its question was open says so
  const keys = [...data.cards.map(x => x.key), ...data.seen.map(x => `seen/${x.id}`)]
  const listed = keys.join('\n')
  useEffect(() => {
    const has = new Set(keys)
    const next = Object.fromEntries(Object.entries(left).filter(([k, g]) => g.busy || !(g.gone && has.has(k))).map(([k, g]) => [k, g.busy || g.gone || has.has(k) ? g : { ...g, gone: true }]))
    if (JSON.stringify(next) !== JSON.stringify(left)) setLeft(next)
    const now = new Set(data.cards.filter(x => x.band === 'now').map(x => x.key))
    if (Object.entries(went).some(([k, g]) => !g.busy && !now.has(k))) setWent(Object.fromEntries(Object.entries(went).filter(([k, g]) => g.busy || now.has(k))))
    if (sure && !has.has(sure.key) && !left[sure.key]) {
      setSure(null)
      setLeft(x => ({ ...x, [sure.key]: { ...sure.place, how: 'away', gone: true, undo: [] } }))
    }
  }, [listed, left, sure, went, data])
  // the words of the open question changed under the reader: it says so, and a click right then counts for nothing
  const asked = sure && data.cards.find(x => x.key === sure.key)
  const saw = asked ? asked.close?.saw ?? null : undefined
  useLayoutEffect(() => {
    if (!sure || saw === undefined || saw === sure.saw) return
    changed.current = Date.now()
    setSure(x => x && { ...x, saw, changed: true })
  }, [saw, sure])

  /** Whether a click is not meant for what it hits: the second one of a double click, wherever the page moved
   *  meanwhile, or one on a button that an update put under the pointer a moment ago */
  const stray = e => {
    const mouse = e?.detail > 0
    const t = Date.now()
    if (t - last.current.at < TWICE_MS && !(mouse && Math.hypot(e.clientX - last.current.x, e.clientY - last.current.y) > 8)) return true
    let el = e?.currentTarget
    while (el && !el.getAttribute?.('data-spot')) el = el.parentNode
    if (mouse && el && t - (spots.current.get(el.getAttribute('data-spot'))?.at ?? 0) < SHIFT_MS) return true
    last.current = { at: t, x: e?.clientX, y: e?.clientY }
    return false
  }
  const put = (key, g) => setLeft(x => { const next = { ...x }; if (g) next[key] = { ...x[key], ...g }; else delete next[key]; return next })
  const tell = (key, words) => setTold(x => { const next = { ...x }; if (words) next[key] = words; else delete next[key]; return next })
  /** Sends a close or a hide whose place already says that it is on its way */
  const send = async (key, act) => {
    const res = await act()
    sending.current.delete(key)
    if (res?.ok) put(key, { busy: false, undo: res.undo ?? [] })
    else if (res?.gone) put(key, { busy: false, how: 'away', many: false, undo: [] })
    else { put(key, null); tell(key, res?.why) }
  }
  const leave = (key, place, how, act, many = false) => {
    if (sending.current.has(key)) return null
    sending.current.add(key)
    tell(key, null)
    setSure(x => (x?.key === key ? null : x))
    put(key, { ...place, how, many, back: false, busy: true, gone: false, failed: false, undo: [] })
    return () => send(key, act)
  }
  return {
    left, sure, told, went, skipped, open, stray,
    isNow: key => data.cards.some(x => x.key === key && x.band === 'now'),
    flip(key, e) { if (!stray(e)) setOpen(x => ({ ...x, [key]: !x[key] })) },
    /** Closes a project at once, or asks first where something would stay open */
    close(card, place, questions, e) {
      if (stray(e)) return
      if (sure?.key === card.key) { setSure(null); return }
      if (staysOpen(card, questions).length) { tell(card.key, null); setSure({ key: card.key, saw: card.close.saw, place }); return }
      want.current = ['data-left', card.key]
      leave(card.key, place, 'close', () => c.projectClose(card))?.()
    },
    surely(card, e) {
      if (stray(e) || Date.now() - changed.current < TWICE_MS) return
      want.current = ['data-left', card.key]
      leave(card.key, sure.place, 'close', () => c.projectClose(card))?.()
    },
    keep(key, e) { if (stray(e)) return; want.current = ['data-head', key]; setSure(null) },
    /** One after the other; what has something open stays and is named */
    async closeAll(cards, questions, e) {
      if (stray(e)) return
      const clear = cards.filter(x => !staysOpen(x, questions).length)
      setSkipped(cards.filter(x => !clear.includes(x)).map(x => x.key))
      want.current = ['data-left', 'all']
      const go = clear.map(x => leave(x.key, { band: 'finished', at: 0, title: x.title }, 'close', () => c.projectClose(x), true)).filter(Boolean)
      for (const one of go) await one()
    },
    hide(x, place, e) {
      if (stray(e)) return
      const key = `seen/${x.id}`
      want.current = ['data-left', key]
      leave(key, place, 'hide', () => c.workHide(x.sid, x.id))?.()
    },
    async undo(list, e) {
      if (stray(e)) return
      const mine = list.filter(k => !sending.current.has(k))
      for (const k of mine) { sending.current.add(k); put(k, { busy: true, back: true, failed: false }) }
      if (list.length === 1 && !left[list[0]].many) want.current = ['data-left', list[0]]
      for (const k of mine) {
        const ok = await c.projectUndo(now.current.left[k]?.undo ?? [])
        sending.current.delete(k)
        put(k, ok ? null : { busy: false, back: false, failed: true })
      }
    },
    async goOn(card, place, e) {
      if (stray(e) || sending.current.has(card.key)) return
      sending.current.add(card.key)
      setWent(x => ({ ...x, [card.key]: { ...place, busy: true } }))
      const ok = await c.projectCoordinator(card.slug)
      sending.current.delete(card.key)
      setWent(x => { const { [card.key]: g, ...rest } = x; return ok ? { ...rest, [card.key]: { ...g, busy: false } } : rest })
    },
    show(key, e) {
      if (stray(e)) return
      const el = [...(root.current?.querySelectorAll?.('[data-head]') ?? [])].find(x => x.getAttribute('data-head') === key)
      el?.scrollIntoView?.({ block: 'center' })
      el?.focus?.()
    },
  }
}

/** Nobody is there who would hear of an answer: a click starts the coordinator again, never anything else does */
function Starter({ slug, c, words = null }) {
  const d = T().delegations
  const [busy, setBusy] = useState(false)
  const starting = useRef(false)                // a second click before the button was drawn busy
  const start = async () => {
    if (starting.current) return
    starting.current = true
    setBusy(true)
    await c.projectCoordinator(slug)
    starting.current = false
    setBusy(false)
  }
  return html`<p class="dlg-start muted small">${words ?? d.noCoordinator} <${Btn} size="sm" busy=${busy} u="project-coordinator" onClick=${start}>${d.startCoordinator}<//></p>`
}

/** One question, answered with the verbs of its inbox item. It is held by its key: whatever comes in meanwhile, it stays
 *  until "Next question", also once it is answered or gone, so one click never answers a second one */
function Asks({ list, answers, cards, known, c }) {
  const d = T().delegations
  const held = useRef(null)                     // the question shown, as last seen
  const place = useRef(0)                       // where it stood, for the next one after it left
  const [given, setGiven] = useState({})        // key -> {how, words, sending, undo, did, note, left}: what was answered here
  const [field, setField] = useState({})        // key -> which line is open ('no' or 'words')
  const [typed, setTyped] = useState({})        // key/how -> the text, kept until it is sent
  const box = useRef(null)
  const want = useRef(null)                     // where the focus goes after the next drawing
  const sending = useRef(new Set())             // a second click before the page was drawn again
  const tap = useRef({})                        // the last click taken on No, Answer or Next question
  const [runs, setRuns] = useState({})          // key -> an agent was started by a yes that was taken back
  const inside = !!box.current?.contains?.(document.activeElement)
  useLayoutEffect(() => {
    const el = box.current
    const to = want.current
    want.current = null
    const line = () => el?.querySelector?.('[data-line]')
    if (to) (el?.querySelector?.(to) ?? line())?.focus?.()
    else if (inside && !el?.contains?.(document.activeElement)) line()?.focus?.()       // what had the focus is gone
  })
  // an answered one that left the list and is back was taken back elsewhere: it asks again
  useEffect(() => {
    const has = new Set(list.map(x => x.key))
    const next = Object.fromEntries(Object.entries(given).filter(([k, g]) => !(g.left && has.has(k) && !g.sending)).map(([k, g]) => [k, g.left || has.has(k) || !known ? g : { ...g, left: true }]))
    if (JSON.stringify(next) !== JSON.stringify(given)) setGiven(next)
  }, [list, given, known])

  const open = list.filter(x => !given[x.key])
  if (!held.current) held.current = open[0] ?? null
  const live = held.current && list.find(x => x.key === held.current.key)
  if (live) held.current = live
  const q = held.current
  if (!q) return null
  const at = open.findIndex(x => x.key === q.key)
  if (at >= 0) place.current = at
  const others = open.filter(x => x.key !== q.key)
  const mine = given[q.key]
  const gone = !mine && !live && known
  const heard = mine && !mine.sending ? answers.find(x => x.id === q.id) : null          // what became of the answer
  const alone = q.mine && cards.find(x => x.key === q.card)?.start
  const how = field[q.key] ?? null
  const text = typed[`${q.key}/${how}`] ?? ''
  const line = '[data-line]'
  const twice = what => {
    if (tap.current.what === what && Date.now() - tap.current.at < TWICE_MS) return true
    tap.current = { what, at: Date.now() }
    return false
  }
  const patch = (key, g) => setGiven(x => { const next = { ...x }; if (g) next[key] = { ...x[key], ...g }; else delete next[key]; return next })
  // the focus goes to the line with the click, never with the result: by then the person may be elsewhere, and where
  // the result takes away what has the focus, the effect above puts it back on the line
  const send = async (by, words = '') => {
    if (sending.current.has(q.key) || mine || (by === 'words' && !words.trim())) return
    sending.current.add(q.key)
    want.current = line
    patch(q.key, { how: by, words: words.trim(), sending: true })
    const res = await c.projectAnswer(q, by, words)
    sending.current.delete(q.key)
    patch(q.key, res?.ok ? { sending: false, undo: res.undo ?? [], did: res.did ?? null, note: res.note ?? '' } : null)
    if (res?.ok) { setField(x => ({ ...x, [q.key]: null })); setTyped(x => ({ ...x, [`${q.key}/${by}`]: '' })) }
  }
  const undo = async () => {
    if (sending.current.has(q.key)) return
    sending.current.add(q.key)
    want.current = line
    patch(q.key, { sending: true })
    const ok = await c.projectUndo(mine.undo)
    sending.current.delete(q.key)
    if (ok && mine.did === 'start') setRuns(x => ({ ...x, [q.key]: true }))
    patch(q.key, ok ? null : { sending: false })
  }
  const toggle = to => {
    if (twice(`${q.key}/${to}`)) return
    want.current = how === to ? `[data-u="project-${to}"]` : '.dlg-say input'
    setField(x => ({ ...x, [q.key]: how === to ? null : to }))
  }
  const fold = keep => {
    want.current = `[data-u="project-${how}"]`
    setField(x => ({ ...x, [q.key]: null }))
    if (!keep) setTyped(x => ({ ...x, [`${q.key}/${how}`]: '' }))
  }
  const next = () => {
    if (twice('next')) return
    held.current = at >= 0 ? open[(at + 1) % open.length] : others[place.current % others.length]
    want.current = line
    setField(x => ({ ...x }))
  }
  const onward = others.length ? html`<${Btn} variant="ghost" cls="dlg-next" u="project-next" onClick=${next}>${d.next}<//>` : null
  const plan = q.yes
  const kept = ['words', 'no'].map(k => typed[`${q.key}/${k}`]).filter(Boolean)
  const label = how === 'no' ? d.noLabel : d.answerLabel
  return html`<section class=${`panel panel-pad dlg-ask${mine || gone ? ' is-over' : ''}`} aria-labelledby="dlg-ask-head" ref=${box}>
    <div class="dlg-label"><h3 class="dlg-label-word" id="dlg-ask-head">${d.asks}</h3>
      ${at >= 0 && open.length > 1 ? html`<span class="dlg-dots" aria-hidden="true">${open.map((x, n) => html`<i key=${x.key} class=${n === at ? 'is-now' : ''}></i>`)}</span>` : null}
      <span class="muted"><${Dots} list=${[at >= 0 ? d.of(at + 1, open.length) : d.left(others.length), isolated(q.title)]} /></span></div>
    <p class="dlg-question" tabindex="-1" data-line=${mine || gone ? undefined : ''}>${isolated(q.summary)}</p>
    ${q.detail ? html`<p class="dlg-why muted">${isolated(q.detail)}</p>` : null}
    ${mine || gone ? html`<div class="btn-row dlg-result">
      <p role="status" tabindex="-1" data-line="">${gone ? d.gone : mine.sending ? html`<${Spinner} /> ${d.sending}`
        : html`<strong>${d.answered} ${mine.how === 'words' ? isolated(mine.words) : d[mine.how]}${mine.how === 'no' && mine.words ? html` (${isolated(mine.words)})` : null}</strong>${mine.did ? ` · ${mine.did === 'failed' && !mine.note ? d.notStarted : d.did[mine.did]}` : ''}${mine.note ? html`${mine.did === 'failed' ? ' ' : ' · '}${isolated(mine.note)}` : null}`}</p>
      ${mine && !mine.sending && mine.undo?.length ? html`<${Btn} u="project-undo" onClick=${undo}>${d.undo}<//>` : null}${onward}</div>
      ${heard ? html`<p class="dlg-told" role="status">${heard.told ? d.told : d.waits}</p>` : null}
      ${gone && kept.length ? html`<p class="dlg-kept muted">${d.kept} ${kept.map((x, i) => html`<span key=${i}>${isolated(x)}</span>`)}</p>` : null}` : html`
    ${runs[q.key] ? html`<p class="dlg-runs" role="status">${d.runs}</p>` : null}
    ${q.back ? html`<p class="dlg-runs" role="status">${d.back[q.back]}</p>` : null}
    <div class="btn-row">
      ${plan ? html`<${Btn} variant="primary" u="project-yes" onClick=${() => send('yes')}>${d.yes}<//>` : null}
      ${q.kind === 'decision' ? html`<${Btn} title=${d.noTitle} pressed=${how === 'no'} u="project-no" onClick=${() => toggle('no')}>${d.no}<//>` : null}
      <${Btn} variant=${q.kind === 'question' ? 'primary' : 'secondary'} pressed=${how === 'words'} u="project-words" onClick=${() => toggle('words')}>${d.answer}<//>
      <${Btn} variant="ghost" u="project-more" onClick=${() => c.openItem(q.key)}>${d.more}<//>${onward}
    </div>
    ${plan ? html`<p class="dlg-does muted small">${d.does[plan.why ?? plan.do]}${plan.command ? html` <code dir="ltr">${plan.command}</code>` : null}</p>` : null}
    ${how ? html`<form class="field-row dlg-say" onSubmit=${e => { e.preventDefault?.(); send(how, text) }}>
      <input class="input" type="text" maxlength="1000" dir="auto" value=${text} aria-label=${label} placeholder=${label}
        onInput=${e => { const v = e.currentTarget.value; setTyped(x => ({ ...x, [`${q.key}/${how}`]: v })) }}
        onKeyDown=${e => { if (e.key === 'Escape' && !e.isComposing) { e.preventDefault(); e.stopPropagation(); fold(true) } }} />
      <${Btn} variant="primary" disabled=${how === 'words' && !text.trim()} u="project-send" onClick=${() => send(how, text)}>${how === 'no' ? d.sendNo : d.send}<//>
      <${Btn} variant="ghost" u="project-cancel" onClick=${() => fold(false)}>${d.cancel}<//>
    </form>` : null}`}
    ${alone && !gone ? html`<${Starter} slug=${q.task} c=${c} />` : null}
  </section>`
}

function Odd({ cards }) {
  const d = T().delegations
  const rows = cards.flatMap(x => x.contradictions.map(o => ({ ...o, title: x.title, at: x.key })))
  if (!rows.length) return null
  return html`<section class="panel panel-pad dlg-odd" aria-labelledby="dlg-odd-head"><h3 class="dlg-label-word" id="dlg-odd-head">${d.oddTitle}</h3>
    <ul>${rows.map(o => html`<li key=${`${o.at}/${o.kind}/${o.parts.join()}`}><${Said} words=${d.odd[o.kind](o.parts.length)} put=${{ ids: bold(o.parts.join(', ')), title: bold(o.title) }} />${o.red?.length
      ? html`<${Said} words=${d.red(o.red.length)} put=${{ ids: bold(o.red.join(', ')) }} />` : null}${o.answer
      ? html` <${Said} words=${d.yourAnswer} put=${{ answer: o.answer.how === 'approve' ? d.yes : isolated(o.answer.text || (o.answer.how === 'close' ? d.closed : d.no)) }} />` : null}</li>`)}</ul></section>`
}

/** What stands under a part: who works on it, what it waits for, and a red CI the state itself does not name */
function Foot({ p }) {
  const d = T().delegations
  const rows = [p.agents.length ? html`<${Dot} token="success" pulse />${d.agents(p.agents.length)}` : null,
    p.state === 'open' && !p.agents.length ? (p.waits_for.length ? d.waitsFor(p.waits_for.length) : d.canStart) : null,
    p.held ? heldWord(p.held) : null, p.answer ? d.given[p.answer] : null,
    p.github === 'open' && p.ci === 'failing' && p.shown !== 'stuck' ? html`<${Dot} token="danger" />${d.ci.failing}` : null].filter(Boolean)
  return rows.length ? html`<span class="dlg-feet">${rows.map((x, i) => html`<span class="dlg-foot" key=${i}>${x}</span>`)}</span>` : null
}

const heldWord = h => (h.until ? T().delegations.held.until(formatDay(h.until, language())) : T().delegations.held.waits)

function Tile({ p, at, open, c }) {
  const d = T().delegations
  return html`<button type="button" class=${`dlg-tile is-${p.shown}${open ? ' is-picked' : ''}`} data-part=${p.id} data-u="project-part" aria-haspopup="dialog" onClick=${() => c.projectPart(at)}>
    <${State} of=${p.shown} /><span class="dlg-what">${isolated(p.what)}</span>
    <${Foot} p=${p} />
  </button>`
}

/** The columns of the flow, from the left, each a list of parts (`id`) and free slots (`slot`). A need that skips a column
 *  gets a slot in it, so its line runs through free ground and never behind a tile; `ways` names what each line passes */
export function lanes(parts, edges) {
  const col = Object.fromEntries(parts.map(p => [p.id, p.column]))
  const cols = Array.from({ length: Math.max(...parts.map(p => p.column)) + 1 }, (_, n) => parts.filter(p => p.column === n).map(p => ({ id: p.id, before: [] })))
  const nodes = new Map(cols.flat().map(x => [x.id, x]))
  const ways = {}
  for (const [a, z] of edges) {
    const way = [a]
    for (let n = col[a] + 1; n < col[z]; n++) {
      const slot = `${a}@${n}`                 // the needs of one part share its slot
      if (!nodes.has(slot)) {
        nodes.set(slot, { slot, before: [way.at(-1)] })
        cols[n].push(nodes.get(slot))
      }
      way.push(slot)
    }
    nodes.get(z).before.push(way.at(-1))
    ways[`${a}>${z}`] = [...way, z]
  }
  // each stands level with what it follows, as far as the others allow
  const level = new Map()
  cols.forEach((list, n) => {
    if (n) list.forEach(x => { x.level = x.before.length ? x.before.reduce((sum, b) => sum + level.get(b), 0) / x.before.length : 1 })
    if (n) list.sort((x, y) => x.level - y.level)
    list.forEach((x, i) => level.set(x.id ?? x.slot, (i + 0.5) / list.length))
  })
  return { cols, ways }
}

/** The parts in columns by what they need, a line for each need. The lines are measured after the tiles stand */
function Flow({ card, open, tile }) {
  const box = useRef(null)
  const [lines, setLines] = useState({})
  const { cols, ways } = lanes(card.parts, card.edges)
  const draw = () => {
    const el = box.current
    if (!el?.getBoundingClientRect) return
    const base = el.getBoundingClientRect()
    const spot = Object.fromEntries([...el.querySelectorAll('[data-part], [data-slot]')].map(x => [x.getAttribute('data-part') ?? x.getAttribute('data-slot'), x.getBoundingClientRect()]))
    const mid = id => spot[id].top + spot[id].height / 2 - base.top
    const next = Object.fromEntries(Object.entries(ways).filter(([, way]) => way.every(x => spot[x])).map(([edge, way]) => [edge, way.slice(1).reduce((path, id, i) => {
      const x = spot[id].left - base.left
      return `${path}H${x - 40}C${x - 18} ${mid(way[i])} ${x - 22} ${mid(id)} ${x} ${mid(id)}`
    }, `M${spot[way[0]].right - base.left} ${mid(way[0])}`)]))
    setLines(was => (JSON.stringify(was) === JSON.stringify(next) ? was : next))
  }
  useEffect(draw)
  useEffect(() => {
    if (typeof ResizeObserver !== 'function' || !box.current) return undefined
    const eye = new ResizeObserver(draw)
    eye.observe(box.current)
    return () => eye.disconnect()
  }, [card.key])
  const by = new Map(card.parts.map(p => [p.id, p]))
  return html`<div class="dlg-flow" role="group" aria-label=${T().delegations.parts(card.title)}><div class="dlg-flow-in" ref=${box}>
    <svg class="dlg-lines" aria-hidden="true" focusable="false">${card.edges.map(([a, z]) => html`<path key=${`${a}>${z}`} data-edge=${`${a}>${z}`}
      class=${open === a || open === z ? 'is-near' : ''} d=${lines[`${a}>${z}`] ?? ''} />`)}</svg>
    ${cols.map((list, n) => html`<div class="dlg-col" key=${n}>${list.map(x => (x.slot ? html`<span class="dlg-slot" key=${x.slot} data-slot=${x.slot} aria-hidden="true"></span>` : tile(by.get(x.id))))}</div>`)}
  </div></div>`
}

function AgentRow({ a, s }) {
  const d = T().delegations
  return html`<li><${Dot} token="success" pulse /><span>${a.description ? isolated(a.description) : `${a.type}, ${d.unnamed}`}</span>${a.since_ms
    ? html`<span class="muted small mono">${duration(Math.max(0, (s.now || Date.now()) - a.since_ms))}</span>` : null}</li>`
}

function Agents({ list, more, s }) {
  const d = T().delegations
  return html`<ul class="dlg-now">${list.map(a => html`<${AgentRow} key=${a.id} a=${a} s=${s} />`)}${more > 0 ? html`<li class="muted">${d.moreAgents(more)}</li>` : null}</ul>`
}

/** A project nobody split yet: who is on it, and what the person can do about it */
function Unsplit({ card, c, row }) {
  const u = T().delegations.unsplit
  const say = u.say(`work/${card.key}/STATUS.md`)
  if (card.unsplit === 'nobody' && card.start && !row) return null    // the start says it
  return html`<p class="dlg-unsplit" role="status">${u[card.unsplit]}</p>
    ${card.unsplit === 'unaware' ? html`<div class="dlg-say-it"><code>${say}</code><${Btn} icon="copy" u="project-copy" onClick=${() => c.copy(say)}>${u.copy}<//></div>` : null}`
}

/** The parts whose finished ones are folded away stand in columns of their own */
export function levels(parts, edges) {
  const col = {}
  const of = id => (col[id] ??= 1 + Math.max(-1, ...edges.filter(([, z]) => z === id).map(([a]) => of(a))))
  return parts.map(p => ({ ...p, column: of(p.id) }))
}

/** The parts of a project: the bar, the finished ones as one line that opens, and what is open or at work. `whole`: an
 *  opened row with nothing left to do shows them at once */
function Parts({ card, s, c, h, whole = false }) {
  const d = T().delegations
  const over = card.parts.filter(p => ['done', 'dropped'].includes(p.shown))
  const rest = card.parts.filter(p => !over.includes(p))
  const all = whole && !rest.length
  const fold = `parts/${card.key}`
  const shown = all || h.open[fold]
  const picked = card.parts.find(p => `${card.key}/${p.id}` === s.ui.projectPart)?.id ?? null
  const tile = p => html`<${Tile} key=${p.id} p=${p} at=${`${card.key}/${p.id}`} open=${picked === p.id} c=${c} />`
  const tiles = (list, words) => (list.length ? html`<div class="dlg-tiles" role="group" aria-label=${words}>${list.map(tile)}</div>` : null)
  const flow = flowOf(card, s, h)
  return html`<div class="dlg-bar" aria-hidden="true">${BAR.flatMap(st => card.parts.filter(p => p.shown === st).map(p => html`<i key=${p.id} class=${`is-${st}`}></i>`))}</div>
    ${over.length && !all ? html`<button type="button" class="dlg-fold" data-u="project-fold" aria-expanded=${shown ? 'true' : 'false'} onClick=${e => h.flip(fold, e)}><${Turn} />${d.folded(over.filter(p => p.shown === 'done').length, over.filter(p => p.shown === 'dropped').length)}</button>` : null}
    ${flow ? html`<${Flow} card=${flow} open=${picked} tile=${tile} />`
      : html`${shown ? tiles(over, d.parts(card.title)) : null}${tiles(rest, d.parts(card.title))}`}`
}

/** What the flow draws: all parts, or without the finished ones while those are folded; null where no line is left */
function flowOf(card, s, h) {
  if (s.ui.projectView !== 'flow') return null
  const rest = card.parts.filter(p => !['done', 'dropped'].includes(p.shown))
  if (h.open[`parts/${card.key}`] || !rest.length && card.band !== 'now') return card.edges.length ? card : null
  const on = new Set(rest.map(p => p.id))
  const edges = card.edges.filter(e => e.every(x => on.has(x)))
  return edges.length ? { ...card, parts: levels(rest, edges), edges } : null
}

const Turn = () => html`<span class="dlg-turn" aria-hidden="true"><${Icon} name="chevronRight" size=${18} /></span>`
const Told = ({ words }) => (words ? html`<p class="dlg-broken" role="status">${words}</p>` : null)
const moved = (ms, s) => (ms ? (isoDate(ms) === isoDate(s.now || Date.now()) ? T().delegations.movedToday : T().delegations.moved(day(ms))) : null)

/** The question before a project with something open is closed, in its place, with all that stays open in it */
function Sure({ card, h, questions }) {
  const d = T().delegations
  if (h.sure?.key !== card.key) return null
  const list = staysOpen(card, questions)
  return html`<div class="dlg-sure" role="alert">
    ${h.sure.changed ? html`<p>${d.close.changed}</p>` : null}
    ${!card.close ? html`<p>${d.close.busy}</p>` : !list.length ? html`<p>${d.close.clear}</p>` : html`<p>${d.close.still}</p>
      <ul>${list.map(x => html`<li key=${x.kind}>${d.stays[x.kind](x.n)}${x.names.length ? html`: ${x.names.slice(0, NAMED).map((n, i) => html`<${Keep} key=${i}>${i ? ', ' : ''}${isolated(d.quoted(n))}<//>`)}${x.n > Math.min(x.names.length, NAMED)
        ? ` ${d.moreAgents(x.n - Math.min(x.names.length, NAMED))}` : ''}` : null}</li>`)}</ul><p>${d.close.sure}</p>`}
    <div class="btn-row" data-spot=${`sure/${card.key}`}>${card.close ? html`<${Btn} variant="primary" u="project-close-sure" onClick=${e => h.surely(card, e)}>${list.length ? d.close.anyway : d.close.close}<//>` : null}
      <${Btn} variant="ghost" u="project-close-not" onClick=${e => h.keep(card.key, e)}>${d.cancel}<//></div></div>`
}

/** What stands where a project or a recognised session was: on its way out, gone with its Undo, or gone elsewhere */
function Left({ k, g, h }) {
  const d = T().delegations
  const words = g.busy ? html`<${Spinner} /> ${g.back ? d.close.back : d.close.closing} <span class="muted">${isolated(g.title)}</span>`
    : g.how === 'away' ? html`<b>${isolated(g.title)}</b> <span class="muted">${k.startsWith('seen/') ? d.found.away : d.close.away}</span>`
    : g.how === 'hide' ? html`${isolated(d.quoted(g.title))} ${d.found.gone}` : html`<b>${d.close.closed}</b> <span class="muted">${isolated(g.title)}</span>`
  return html`<div class="dlg-left" data-row=${k} data-spot=${`left/${k}`}><span role="status" tabindex="-1" data-left=${k}>${words}${g.failed ? html` ${d.close.notBack}` : null}</span>
    ${!g.busy && g.undo.length ? html`<${Btn} variant="ghost" u="project-left-undo" onClick=${e => h.undo([k], e)}>${d.undo}<//>` : null}</div>`
}

function Card({ card, s, c, h, place, questions }) {
  const d = T().delegations
  const count = st => card.parts.filter(p => p.shown === st).length
  const agents = [...card.parts.flatMap(p => p.agents), ...card.agents]
  const asks = staysOpen(card, questions).length > 0
  const meta = [card.problem || card.unsplit ? null : d.done(card.done, card.total), card.asks ? d.asksHere(card.asks) : null, count('stuck') ? d.stuckHere(count('stuck')) : null,
    card.stream ? d.stream : null, card.tab?.workspace ? html`${d.workspace} ${isolated(card.tab.workspace)}` : null, moved(card.quiet_since_ms, s)]
  return html`<section class=${`panel panel-pad dlg-card${!card.problem && !card.unsplit && flowOf(card, s, h) ? ' is-wide' : ''}`} data-row=${card.key} aria-labelledby=${titleId(card)}>
    <div class="dlg-card-head"><div><h4 class="dlg-title" id=${titleId(card)} tabindex="-1" data-head=${card.key}>${isolated(card.title)}</h4><p class="muted small"><${Dots} list=${meta} /></p></div>
      <div class="btn-row" data-spot=${card.key}>${card.close && !personOf(s) ? html`<${Btn} variant="ghost" u="project-close" onClick=${e => h.close(card, place, questions, e)}>${asks ? d.close.ask : d.close.close}<//>` : null}
      ${card.tab ? html`<${Btn} title=${card.tab.name} u="project-tab" onClick=${() => jumpToTab(s, c, card.tab.ref)}>${T().btnToTab}<//>` : null}</div></div>
    <${Told} words=${h.told[card.key]} /><${Sure} card=${card} h=${h} questions=${questions} />
    <${Inside} card=${card} s=${s} c=${c} h=${h} />
    ${card.running ? html`<${Agents} list=${agents} more=${card.more_agents} s=${s} />` : card.unsplit || !s.projects.data.sources.sessions ? null : html`<p class="muted small dlg-now">${d.noAgent}</p>`}
    ${card.failed ? html`<p class="dlg-broken" role="status">${d.startFailed} ${isolated(card.failed)}</p>` : null}
    ${card.start ? html`<${Starter} slug=${card.slug} c=${c} words=${card.unsplit ? d.unsplit.nobody : null} />` : null}
  </section>`
}

const titleId = card => `dlg-${card.key.replace('/', '-')}`

/** What a card and an opened row hold: why the list cannot be read, that there is none yet, or the parts */
function Inside({ card, s, c, h, row = false }) {
  if (card.problem) return html`<p class="dlg-broken" role="note">${T().delegations.broken} ${isolated(card.problem)}</p>`
  return card.unsplit ? html`<${Unsplit} card=${card} c=${c} row=${row} />` : html`<${Parts} card=${card} s=${s} c=${c} h=${h} whole=${row} />`
}

const Warn = ({ children }) => html`<span class="dlg-state is-decision"><${Mark} of="stuck" /><span>${children}</span></span>`

/** A project that rests or is finished: one line, its parts only once it is opened */
function Row({ card, s, c, h, place, questions }) {
  const d = T().delegations
  const rests = card.band === 'resting'
  const open = !!h.open[card.key]
  const stays = staysOpen(card, questions)
  const next = card.parts.find(p => p.id === card.next?.[0])
  const mine = !personOf(s)
  const quiet = card.quiet_since_ms
  const count = card.unsplit || card.problem ? null : d.done(card.done, card.total)
  return html`<li class="dlg-row" data-row=${card.key}><div class="dlg-row-head"><div class="dlg-row-text"><h4 class="dlg-row-h"><button type="button" class="dlg-row-open" id=${titleId(card)} data-head=${card.key} data-u="project-row" aria-expanded=${open ? 'true' : 'false'} onClick=${e => h.flip(card.key, e)}><${Turn} /><span>${isolated(card.title)}</span></button></h4>
    <p class="dlg-row-meta">${rests ? html`<span>${[count, card.stream ? d.stream : null, quiet ? d.quiet(day(quiet)) : null].filter(Boolean).join(', ')}</span>`
      : html`<span class="dlg-state is-done"><${Mark} of="done" />${[count, moved(quiet, s)].filter(Boolean).join(', ')}</span>`}
      ${card.problem ? html`<${Warn}>${d.unreadable}<//>` : card.unsplit ? html`<span>${d.noParts}</span>` : null}
      ${next ? html`<span>${d.nextPart} ${isolated(d.quoted(next.what))}</span>` : null}
      ${stays.filter(x => x.kind !== 'parts').map(x => html`<${Warn} key=${x.kind}>${d.stays[x.kind](x.n)}<//>`)}</p></div>
    <div class="btn-row" data-spot=${card.key}>${card.tab ? html`<${Btn} variant=${rests && !card.start ? 'secondary' : 'ghost'} title=${card.tab.name} u="project-tab" onClick=${() => jumpToTab(s, c, card.tab.ref)}>${T().btnToTab}<//>` : null}
      ${rests && card.start && mine ? html`<${Btn} busy=${!!h.went[card.key]?.busy} u="project-go-on" onClick=${e => h.goOn(card, place, e)}>${card.unsplit ? d.startCoordinator : d.goOn}<//>` : null}
      ${card.close && mine ? html`<${Btn} variant=${rests ? 'ghost' : 'secondary'} u="project-close" onClick=${e => h.close(card, place, questions, e)}>${rests && stays.length ? d.close.ask : d.close.close}<//>` : null}</div></div>
    ${card.failed ? html`<p class="dlg-broken dlg-row-told" role="status">${d.startFailed} ${isolated(card.failed)}</p>` : null}
    ${h.told[card.key] ? html`<div class="dlg-row-told"><${Told} words=${h.told[card.key]} /></div>` : null}
    <${Sure} card=${card} h=${h} questions=${questions} />
    ${open ? html`<div class="dlg-row-body"><${Inside} card=${card} s=${s} c=${c} h=${h} row /></div>` : null}</li>`
}

/** What is said of a recognised session: how long it is at it, and which task it seems to work on, which can be wrong */
function foundMeta(x, s) {
  const d = T().delegations
  const now = s.now || Date.now()
  const began = x.started_ms ? now - x.started_ms : null
  return [x.tab?.workspace ? html`${d.workspace} ${isolated(x.tab.workspace)}` : x.workspace ? html`${d.workspace} ${isolated(x.workspace)}` : x.project ? isolated(x.project) : null,
    began === null ? null : began < 86400000 ? d.found.started(duration(Math.max(0, began))) : d.found.startedOn(day(x.started_ms)),
    x.quiet_since_ms ? d.quietFor(duration(Math.max(0, now - x.quiet_since_ms))) : x.running ? d.agents(x.running) : d.found.works]
}
const foundName = x => x.tab?.name ?? x.name

function FoundActs({ x, s, c, h, place, tab = false }) {
  const d = T().delegations
  return html`<div class="btn-row" data-spot=${`seen/${x.id}`}>${tab && x.tab ? html`<${Btn} variant="ghost" title=${x.tab.name} u="project-loose-tab" onClick=${() => jumpToTab(s, c, x.tab.ref)}>${T().btnToTab}<//>` : null}
    ${x.sid && !personOf(s) ? html`<${Btn} u="project-from-session" onClick=${e => { if (!h.stray(e)) c.projectForm(x.sid, { name: foundName(x), area: x.tab?.workspace ?? x.workspace, goal: x.goal }) }}>${d.found.keep}<//>
      <${Btn} variant="ghost" u="project-hide" onClick=${e => h.hide(x, place, e)}>${d.found.not}<//>` : null}</div>`
}

const Task = ({ x }) => (x.task ? html`<p class="muted small dlg-note">${T().delegations.found.task} ${isolated(x.task.title)}</p>` : null)

/** Work without a project that the server recognised, while somebody is at it */
function Found({ x, s, c, h, place }) {
  const d = T().delegations
  const key = `seen/${x.id}`
  return html`<section class="panel panel-pad dlg-found" data-row=${key} aria-labelledby=${`dlg-seen-${x.id}`}>
    <div class="dlg-card-head"><div><h4 class="dlg-title" id=${`dlg-seen-${x.id}`} tabindex="-1" data-head=${key}>${isolated(foundName(x))}</h4>
      <p class="muted small dlg-meta"><span class="chip">${d.found.chip}</span><span><${Dots} list=${foundMeta(x, s)} /></span></p><${Task} x=${x} /></div>
      ${x.tab ? html`<${Btn} title=${x.tab.name} u="project-loose-tab" onClick=${() => jumpToTab(s, c, x.tab.ref)}>${T().btnToTab}<//>` : null}</div>
    ${x.running ? html`<${Agents} list=${x.agents} more=${x.more_agents} s=${s} />` : null}
    <${Told} words=${h.told[key]} /><${FoundActs} x=${x} s=${s} c=${c} h=${h} place=${place} /></section>`
}

function FoundRow({ x, s, c, h, place }) {
  const d = T().delegations
  const key = `seen/${x.id}`
  return html`<li class="dlg-row" data-row=${key}><div class="dlg-row-head"><div class="dlg-row-text"><h4 class="dlg-row-h dlg-row-name" tabindex="-1" data-head=${key}>${isolated(foundName(x))}</h4>
      <p class="dlg-row-meta"><span class="chip">${d.found.chip}</span><span><${Dots} list=${foundMeta(x, s)} /></span></p><${Task} x=${x} /></div>
    <${FoundActs} x=${x} s=${s} c=${c} h=${h} place=${place} tab /></div>
    ${h.told[key] ? html`<div class="dlg-row-told"><${Told} words=${h.told[key]} /></div>` : null}</li>`
}

/** The rows of a band with what left it in its old place: `draw(x, place)` for one that is there */
function lined(band, list, h, draw) {
  const here = list.filter(x => !h.left[x.key])
  const out = here.map((x, i) => draw(x, { band, at: i, title: x.title }))
  const gone = [...Object.entries(h.left).filter(([, g]) => g.band === band && !g.many).map(([k, g]) => ({ k, at: g.at, line: html`<${Left} k=${k} g=${g} h=${h} />` })),
    ...Object.entries(h.went).filter(([k, g]) => g.band === band && h.isNow(k)).map(([k, g]) => ({ k: `went/${k}`, at: g.at, line: html`<${Went} k=${k} g=${g} h=${h} />` }))]
  for (const g of gone.sort((a, b) => a.at - b.at)) out.splice(Math.min(g.at, out.length), 0, band === 'now' ? html`<${Keep} key=${`left/${g.k}`}>${g.line}<//>` : html`<li class="dlg-row" key=${`left/${g.k}`}>${g.line}</li>`)
  return out
}

function Went({ k, g, h }) {
  const d = T().delegations
  return html`<div class="dlg-left" data-row=${k} data-spot=${`went/${k}`}><span role="status" tabindex="-1" data-left=${k}><b>${isolated(d.quoted(g.title))}</b> ${d.went}</span><${Btn} variant="ghost" u="project-show" onClick=${e => h.show(k, e)}>${d.show}<//></div>`
}

/** What "Close all" did, as one line above the rows, and what it left out */
function Together({ h, cards }) {
  const d = T().delegations
  const mine = Object.entries(h.left).filter(([, g]) => g.many)
  const out = cards.filter(x => h.skipped.includes(x.key) && !h.left[x.key])
  const busy = mine.some(([, g]) => g.busy)
  if (!mine.length) return null
  const back = mine.filter(([, g]) => g.undo.length)
  const taking = mine.some(([, g]) => g.busy && g.back)
  return html`<li class="dlg-row"><div class="dlg-left" data-row="all" data-spot="left/all"><span role="status" tabindex="-1" data-left="all">${busy ? html`<${Spinner} /> ${taking ? d.close.back : d.close.closingAll(mine.length)}` : html`<b>${d.close.closedAll(mine.length)}</b>`}
      ${mine.some(([, g]) => g.failed) ? ` ${d.close.notBack}` : ''}${out.length ? html`<span class="dlg-out muted">${d.close.out} ${out.map((x, i) => html`<${Keep} key=${x.key}>${i ? ', ' : ''}${isolated(d.quoted(x.title))}<//>`)}</span>` : null}</span>
    ${!busy && back.length ? html`<${Btn} variant="ghost" u="project-left-undo" onClick=${e => h.undo(back.map(([k]) => k), e)}>${d.undo}<//>` : null}</div></li>`
}

function Band({ id, sub = null, act = null, children }) {
  return html`<section class="dlg-sec" data-band=${id} aria-labelledby=${`dlg-sec-${id}`}><div class="dlg-sec-head" data-spot=${`band/${id}`}><h3 class="dlg-sec-h" id=${`dlg-sec-${id}`}>${T().delegations.band[id]}</h3>${sub ? html`<p class="muted small">${sub}</p>` : null}${act}</div>${children}</section>`
}

/** Now, resting, finished: a band without anything in it does not show, but the first one always does */
function Bands({ data, s, c, h }) {
  const d = T().delegations
  const of = band => ({ cards: data.cards.filter(x => x.band === band), seen: data.seen.filter(x => x.band === band).map(x => ({ x, key: `seen/${x.id}`, title: foundName(x) })) })
  const q = data.questions
  const now = of('now')
  const resting = of('resting')
  const finished = of('finished')
  const inNow = lined('now', [...now.cards, ...now.seen], h, (x, place) => (x.x ? html`<${Found} key=${x.key} x=${x.x} s=${s} c=${c} h=${h} place=${place} />` : html`<${Card} key=${x.key} card=${x} s=${s} c=${c} h=${h} place=${place} questions=${q} />`))
  const row = (x, place) => (x.x ? html`<${FoundRow} key=${x.key} x=${x.x} s=${s} c=${c} h=${h} place=${place} />` : html`<${Row} key=${x.key} card=${x} s=${s} c=${c} h=${h} place=${place} questions=${q} />`)
  const inResting = lined('resting', [...resting.cards, ...resting.seen], h, row)
  const inFinished = lined('finished', finished.cards, h, row)
  const still = finished.cards.filter(x => x.close && !h.left[x.key])
  const many = !personOf(s) && still.length > 1 && still.some(x => !staysOpen(x, q).length)
  const together = Object.values(h.left).some(g => g.many)
  const none = !data.sources.sessions ? d.noSessions : data.cards.length + data.seen.length + data.also.length ? d.idle : d.empty
  return html`<${Band} id="now" sub=${now.seen.some(x => !h.left[x.key]) ? d.nowSub : null}>
      ${inNow.length ? html`<div class="dlg-grid">${inNow}</div>` : html`<p class="muted dlg-none">${none}</p>`}
      ${data.also.length ? html`<p class="muted small dlg-else">${d.also} ${data.also.map((x, i) => html`<${Keep} key=${x.id}>${i ? ', ' : ''}${x.tab ? html`<button type="button" class="dlg-link" title=${x.tab.name} data-u="project-also-tab" onClick=${() => jumpToTab(s, c, x.tab.ref)}>${isolated(foundName(x))}</button>`
        : isolated(foundName(x))}${x.tab?.workspace ?? x.workspace ? html` (${isolated(x.tab?.workspace ?? x.workspace)})` : null}<//>`)}</p>` : null}<//>
    ${inResting.length ? html`<${Band} id="resting"><ul class="panel dlg-rows">${inResting}</ul><//>` : null}
    ${inFinished.length || together ? html`<${Band} id="finished" act=${many ? html`<${Btn} variant="ghost" u="project-close-all" onClick=${e => h.closeAll(still, q, e)}>${d.close.all}<//>` : null}>
      <ul class="panel dlg-rows"><${Together} key="all" h=${h} cards=${finished.cards} />${inFinished}</ul><//>` : null}`
}

/** The sentence under the heading. Nothing is said to be so that nobody could read */
function headline(data, h) {
  const d = T().delegations.head
  const count = band => data.cards.filter(x => x.band === band && !h.left[x.key]).length + data.seen.filter(x => x.band === band && !h.left[`seen/${x.id}`]).length
  const [now, resting, finished] = ['now', 'resting', 'finished'].map(count)
  const words = [now || data.sources.sessions ? d.now(now) : null, resting ? d.resting(resting) : null, finished ? d.finished(finished) : null, data.questions.length || data.sources.inbox ? d.waits(data.questions.length) : d.unknown].filter(Boolean).join(', ')
  return words[0].toUpperCase() + words.slice(1)
}

function Links({ ids, card, none, c }) {
  if (!ids.length) return html`<span class="muted">${none}</span>`
  const by = new Map(card.parts.map(p => [p.id, p]))
  return html`<ul class="dlg-links">${ids.map(id => html`<li key=${id}><button type="button" class="dlg-link" data-u="project-part-link" onClick=${() => c.projectPart(`${card.key}/${id}`)}>${isolated(by.get(id)?.what ?? id)}</button>
    ${by.get(id) ? html`<${State} of=${by.get(id).shown} />` : null}</li>`)}</ul>`
}

/** One part beside the page. Escape closes it (app.js), the focus goes back to the tile (overlays.js Drawer) */
function PartPanel({ card, p, s, c }) {
  const d = T().delegations
  const f = d.part
  // a link to another part changes the panel under the reader: the focus goes to its new heading
  const was = useRef(p.id)
  useLayoutEffect(() => {
    if (was.current === p.id) return
    was.current = p.id
    const head = document.getElementById?.('dlg-part-title')
    head?.setAttribute('tabindex', '-1')
    head?.focus?.()
  }, [p.id])
  const row = (name, body) => html`<dt>${name}</dt><dd>${body}</dd>`
  return html`<${Drawer} title=${isolated(p.what)} id="dlg-part" cls="dlg-panel" onClose=${() => c.projectPart(null)}>
    <p class="dlg-panel-state"><${State} of=${p.shown} />${p.shown !== p.state && !p.answer ? html` <span class="muted small">(${d.state[p.state]})</span>` : null}${p.held ? html` <span class="muted small">${heldWord(p.held)}</span>` : null}${p.answer ? html` <span class="muted small">${d.given[p.answer]}</span>` : null}<span class="muted small mono">${p.id}</span></p>
    <dl class="dlg-facts">
      ${row(f.needs, html`<${Links} ids=${p.needs} card=${card} none=${f.none} c=${c} />`)}
      ${row(f.after, html`<${Links} ids=${p.after} card=${card} none=${f.none} c=${c} />`)}
      ${row(f.pull, p.pr ? html`<a href=${p.url} target="_blank" rel="noopener noreferrer">${p.pr}</a> <span class="muted">${[d.github[p.github] ?? d.github.unknown, p.github === 'open' ? d.ci[p.ci] : null].filter(Boolean).join(', ')}</span>`
        : html`<span class="muted">${f.noPull}</span>`)}
      ${p.repo ? row(f.repo, isolated(p.repo)) : null}
      ${p.branch ? row(f.branch, html`<code>${isolated(p.branch)}</code>`) : null}
      ${p.result ? row(f.result, isolated(p.result)) : null}
      ${row(f.checked, p.checked ? isolated(p.checked) : html`<span class="muted">${f.notChecked}</span>`)}
      ${row(f.agents, p.agents.length ? html`<${Agents} list=${p.agents} more=${0} s=${s} />` : html`<span class="muted">${d.noAgent}</span>`)}
    </dl>
    ${card.tab ? html`<${Btn} title=${card.tab.name} u="project-part-tab" onClick=${() => jumpToTab(s, c, card.tab.ref)}>${T().btnToTab}<//>` : null}
  <//>`
}

/** The form of a new project, or of a session that becomes one. What is typed lives in the page's state (app.js
 *  projectDrafts), so it outlives Escape and every live update; only Cancel and a made project take it away */
function ProjectForm({ of, s, c }) {
  const f = T().delegations.form
  const own = of !== 'new'
  const draft = s.ui.projectDrafts?.[of]
  const opened = useRef(Date.now())
  const said = useRef(null)
  useEffect(() => { if (draft?.why) said.current?.focus?.() }, [draft?.why])
  if (!draft) return null
  const off = !own && !canTab(s, 'launch')
  const put = key => e => c.projectType(of, { [key]: e.currentTarget.value })
  // the second click of a double click on the button that opened it lands beside the form
  const close = () => { if (Date.now() - opened.current >= TWICE_MS) c.projectForm(null) }
  const areas = s.boot?.config?.areas ?? []
  return html`<${Drawer} title=${own ? f.sessionTitle : f.title} id="dlg-form" cls="dlg-panel" onClose=${close}>
    <form class="dlg-form" onSubmit=${e => { e.preventDefault?.(); if (!off) c.projectCreate(of) }}>
      ${own ? html`<p class="muted">${f.sessionSub}</p>` : null}
      <label><span>${f.goal}</span><textarea class="input textarea" rows="6" maxlength="8000" dir="auto" required data-autofocus readonly=${draft.sending} value=${draft.goal} onInput=${put('goal')}></textarea></label>
      <label><span>${f.released}</span><textarea class="input textarea" rows="2" maxlength="8000" dir="auto" readonly=${draft.sending} value=${draft.released} aria-describedby="dlg-form-released dlg-form-always" onInput=${put('released')}></textarea></label>
      <p class="muted small" id="dlg-form-released">${f.releasedHint}</p>
      <p class="dlg-always" id="dlg-form-always">${f.always}</p>
      <label><span>${f.name}</span><input class="input" type="text" maxlength="80" dir="auto" readonly=${draft.sending} value=${draft.name} aria-describedby="dlg-form-name" onInput=${put('name')} /></label>
      <p class="muted small" id="dlg-form-name">${f.nameHint}</p>
      ${areas.length ? html`<label><span>${f.area}</span><select class="input" disabled=${draft.sending} value=${draft.area} onChange=${put('area')}>
        <option value="" selected=${!draft.area}>${f.noArea}</option>${areas.map(a => html`<option key=${a} value=${a} selected=${a === draft.area}>${a}</option>`)}</select></label>` : null}
      ${off ? html`<p class="dlg-broken" role="status">${f.noLaunch}</p>` : null}
      ${draft.why ? html`<p class="dlg-broken" role="alert" tabindex="-1" ref=${said}>${isolated(draft.why)}</p>` : null}
      ${draft.sending ? html`<p role="status"><${Spinner} /> ${own ? f.sendingSession : f.sending}</p>` : null}
      <div class="btn-row"><button type="submit" class="btn btn-primary btn-sm" data-u="project-create" disabled=${off || !draft.goal.trim() || draft.sending} aria-busy=${draft.sending ? 'true' : undefined}><span class="btn-label">${own ? f.createSession : f.create}</span></button>
        <${Btn} variant="ghost" disabled=${draft.sending} u="project-form-cancel" onClick=${() => c.projectForm(null, { drop: of })}>${T().delegations.cancel}<//></div>
    </form>
  <//>`
}

export function DelegationsPage({ s, c }) {
  // read on opening, when the server says something changed (rev), and after a restart
  useEffect(() => { c.loadDelegations() }, [s.delegations?.rev, s.server?.started_ms])
  const { data, status, error } = s.projects ?? {}
  const d = T().delegations
  if (!data) {
    return html`<div class="col col-page dlg"><section class="panel panel-pad" role="status">${status === 'error' ? html`<p>${d.failed} ${error}</p>
      <${Btn} u="project-retry" onClick=${() => c.loadDelegations()}>${T().retry}<//>` : html`<p class="muted"><${Spinner} /> ${d.loading}</p>`}</section></div>`
  }
  return html`<${Projects} data=${data} status=${status} error=${error} s=${s} c=${c} />`
}

function Projects({ data, status, error, s, c }) {
  const d = T().delegations
  const root = useRef(null)
  const h = useSteps(data, c, root)
  // a project the form just made: its card takes the focus, unless the person went on elsewhere
  const made = s.ui.projectMade
  const greeted = useRef(null)
  useEffect(() => {
    if (!made || greeted.current === made || s.ui.projectForm || !data.cards.some(x => x.key === `tasks/${made}`)) return
    greeted.current = made
    const at = document.activeElement
    if (!at || at === document.body || ['project-new', 'project-from-session'].includes(at.getAttribute?.('data-u'))) document.getElementById?.(`dlg-tasks-${made}`)?.focus?.()
    c.projectSeen()
  }, [made, s.ui.projectForm, data])
  const card = data.cards.find(x => String(s.ui.projectPart ?? '').startsWith(`${x.key}/`))
  const launches = canTab(s, 'launch')
  const part = card?.parts.find(p => `${card.key}/${p.id}` === s.ui.projectPart)
  const notes = [data.sources.inbox ? null : d.noInbox, data.sources.sessions || !data.cards.some(x => x.band === 'now') ? null : d.noSessions, data.sources.asking ? d.asking : null].filter(Boolean)
  return html`<div class="col col-page dlg" ref=${root}>
    <div class="dlg-top"><div><h2 class="dlg-h" tabindex="-1" data-head="page">${d.tab}</h2>
      <p class="muted">${headline(data, h)}</p></div>
      <div class="dlg-top-acts">${personOf(s) ? null : html`<${Btn} variant="primary" disabled=${!launches} u="project-new" onClick=${() => c.projectForm('new')}>${d.form.open}<//>`}
      <${Segmented} label=${d.view.label} values=${[['tiles', d.view.tiles], ['flow', d.view.flow]]} current=${s.ui.projectView === 'flow' ? 'flow' : 'tiles'} onPick=${v => c.projectView(v)} u="project-view" /></div></div>
    ${launches || personOf(s) ? null : html`<p class="muted small dlg-nolaunch">${d.form.noLaunch}</p>`}
    ${status === 'error' ? html`<p class="dlg-broken" role="status">${d.failed} ${error}</p>` : null}
    <${Asks} list=${data.questions} answers=${data.answers ?? []} cards=${data.cards} known=${data.sources.inbox} c=${c} />
    <${Odd} cards=${data.cards} />
    <${Bands} data=${data} s=${s} c=${c} h=${h} />
    ${notes.length ? html`<p class="muted small dlg-notes" role="status">${notes.join(' ')}</p>` : null}
    ${part ? html`<${PartPanel} card=${card} p=${part} s=${s} c=${c} />` : null}
    ${s.ui.projectForm && !personOf(s) ? html`<${ProjectForm} key=${s.ui.projectForm} of=${s.ui.projectForm} s=${s} c=${c} />` : null}
  </div>`
}

/** The page's steps for the controller (app.js) */
export function delegationsActions({ get, set, setUi, save, read, act, undo, problem }) {
  let asked = 0
  const creating = new Set()            // a second click before the form was drawn busy
  const patch = (of, x) => setUi(ui => {
    const { [of]: was, ...rest } = ui.projectDrafts ?? {}
    return { projectDrafts: x && was ? { ...rest, [of]: { ...was, ...x } } : x ? { ...rest, [of]: x } : rest }
  })
  /** What a verb of a card came to, once the page was read again. An undo means that it went through */
  const came = async (res, gone, words) => {
    await acts.loadDelegations({ fresh: true })
    const back = (res?.undo ?? []).map(u => u.undo)
    if (res?.ok || back.length) return { ok: true, undo: back }
    const code = res?.error?.code
    const none = !res || (!code && !res.note) || ['network', 'timeout'].includes(code)
    return { ok: false, gone: gone(), why: code === 'point_moved' ? words.moved : none && words.unsure ? words.unsure : `${words.failed} ${code ? problem(res.error) : res?.note ?? ''}`.trim() }
  }
  const acts = {
    async loadDelegations(q = {}) {
      const at = ++asked
      const res = await read(q)
      if (at !== asked) return          // a later reading is on its way: its answer is newer
      set(s => ({ ...s, projects: res.ok ? { status: 'ok', data: res.data, error: null } : { ...s.projects, status: 'error', error: problem(res.error) } }))
    },
    projectView(v) {
      save('bridge-cockpit.projectView', v)
      setUi({ projectView: v })
    },
    projectPart(at) { setUi({ projectPart: at }) },
    /** `how`: yes approves (`said`: what the page said it does, the server starts no agent beyond that), no closes it as
     *  not wanted with the reason, words close it with the answer as its note. `was` and `unanswered`: an answer given
     *  elsewhere, a yes included, is not overrun; `saw`: the command the page showed. `act` hands back what a verb
     *  that failed in a step came to (app.js reply). {ok, undo, did, note}: what the page says in the question's place */
    async projectAnswer(q, how, words) {
      const text = String(words ?? '').replace(/\s+/g, ' ').trim()
      if (how === 'words' && !text) return { ok: false }
      const no = T().delegations.noNote
      const res = how === 'yes' ? await act('do_it', { keys: [q.key], yes: true, said: q.yes.do, ...(q.yes.saw ? { saw: q.yes.saw } : {}), was: 'open' })
        : await act('settle', { keys: [q.key], outcome: how === 'no' ? 'not_doing' : 'done', text: how === 'no' ? (text ? `${no}: ${text}` : no) : text, was: 'open', unanswered: true })
      acts.loadDelegations({ fresh: true })
      const undo = (res?.undo ?? []).map(u => u.undo)
      // an answer that went in although a later step failed is an answer: what failed stands beside it
      return { ok: !!res?.ok || undo.length > 0, undo, did: res?.yes_did ?? null, note: res && !res.ok ? res.yes_failed ?? res.note ?? '' : '' }
    },
    /** Opens the form ('new', or the id of a session with its name, workspace and first prompt), or closes it with null: what was typed
     *  stays for the next time, unless `drop` names the form to forget. A form makes its id when it is new */
    projectForm(of, { name = '', area = '', goal = '', drop = null } = {}) {
      if (drop) patch(drop, null)
      if (of && !get().ui.projectDrafts?.[of]) {
        const { boot, ui } = get()
        const place = (boot?.config?.areas ?? []).find(a => areaKey(a) === areaKey(area)) ?? (boot?.config?.areas ?? []).find(a => ui.area && areaKey(a) === areaKey(ui.area))
        patch(of, { id: roundId(), goal: String(goal ?? ''), released: '', name: String(name ?? '').replace(/\s+/g, ' ').trim().slice(0, 80), area: place ?? '', sending: false, why: null })
      }
      setUi({ projectForm: of })
    },
    projectType(of, x) { if (!creating.has(of)) patch(of, { ...x, why: null }) },
    /** Sends the form (actions_work.py v_project_new), once. A made project closes it, also where its coordinator did not
     *  start (its card says so); anything else leaves it open with the reason and all that was typed */
    async projectCreate(of) {
      const draft = get().ui.projectDrafts?.[of]
      if (!draft || creating.has(of) || !draft.goal.trim()) return false
      creating.add(of)
      patch(of, { sending: true, why: null })
      const filled = Object.fromEntries(['released', 'name', 'area'].filter(k => draft[k].trim()).map(k => [k, draft[k]]))
      const f = T().delegations.form
      let res = null
      try {
        res = await act('project_new', { form: draft.id, goal: draft.goal, ...filled, ...(of === 'new' ? {} : { session: of }) })
      } finally {
        creating.delete(of)
        const slug = res?.project?.slug
        if (slug) {
          patch(of, null)
          setUi(ui => ({ projectMade: slug, projectForm: ui.projectForm === of ? null : ui.projectForm }))
        } else {
          const code = res?.error?.code
          const none = !res || !code && !res.note || ['network', 'timeout'].includes(code)
          patch(of, { sending: false, why: none ? f.unsure : code === 'project_made' ? problem(res.error) : code === 'stale_row' ? f.sessionGone : code === 'driver_cannot' ? f.noLaunch : `${f.failed} ${code ? problem(res.error) : res.note}` })
        }
      }
      await acts.loadDelegations({ fresh: true })
      return !!res?.project
    },
    projectSeen() { setUi({ projectMade: null }) },
    /** The coordinator of a task again (actions_work.py v_coordinator_start) */
    async projectCoordinator(slug) {
      const res = await act('coordinator_start', { slug })
      await acts.loadDelegations({ fresh: true })
      return !!res?.ok
    },
    /** Closes a project whose card showed `close.saw` (actions_work.py v_project_close). {ok, undo}, or why it did not
     *  close, and `gone` where it is no longer listed, so somebody else closed it or this click did without an answer */
    async projectClose(card) {
      const res = await act('project_close', { slug: card.slug, saw: card.close?.saw }, { own: true })
      return came(res, () => !get().projects?.data?.cards.some(x => x.key === card.key), T().delegations.close)
    },
    /** "No project" for this session, kept by the server; its undo is work_unhide */
    async workHide(sid, id) {
      const res = await act('work_hide', { session: sid }, { own: true })
      return came(res, () => !get().projects?.data?.seen.some(x => x.id === id), T().delegations.found)
    },
    /** Takes an answer, a close or a hide back, and is done once the page read it again */
    async projectUndo(list) {
      let ok = true
      for (const u of list) {
        const res = await undo(u)
        ok = !!res && res.ok !== false && ok
      }
      await acts.loadDelegations({ fresh: true })
      return ok
    },
  }
  return acts
}
