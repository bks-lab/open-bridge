// SPDX-License-Identifier: MIT
// The cockpit, the page "Projects" below its questions (views/delegations.js): the cards and rows of the bands now,
// resting and finished, the work the server recognised without a project, what ended, and what a click on one of them
// does. What a click came to is kept here, outside the rows, since a closed project leaves the list.
// Styles: delegations.css under .dlg.

import { html, useEffect, useLayoutEffect, useRef, useState } from '../vendor/htm-preact-3.1.1.module.js'
import { T, language } from '../text.js'
import { canTab, clockTime, duration, errorText, filesOn, FILES_PAGE, formatDay, isoDate, personOf, replySend } from '../logic.js'
import { jumpToTab, pageTitleOf } from './home.js'
import { TAB_MSG_MAX, WORKERS_PAGE } from './nav.js'
import { Btn, Dot, Icon, Spinner } from './parts.js'
import { AskLine, TabReply } from './reply.js'
import { Lines } from './delegations-lines.js'

// the marks of the states, 16 by 16; the word always stands beside them
const MARKS = {
  done: 'M8 1.8a6.2 6.2 0 1 0 0 12.4A6.2 6.2 0 0 0 8 1.8zM5.2 8.2l2 2 3.7-4.1',
  checking: 'M7 2.2a4.8 4.8 0 1 0 0 9.6 4.8 4.8 0 0 0 0-9.6zM10.5 10.5l3.4 3.4',
  building: 'M8 1.8a6.2 6.2 0 1 0 0 12.4A6.2 6.2 0 0 0 8 1.8z',
  open: 'M8 1.8a6.2 6.2 0 1 0 0 12.4A6.2 6.2 0 0 0 8 1.8z',
  decision: 'M8 1.6 14.4 8 8 14.4 1.6 8zM8 5.2v3.4M8 10.8v.1',
  answered: 'M2.5 3.2h11v7.6H7.4L4.6 13.4v-2.6H2.5zM5.4 7l1.8 1.7 3.4-3.4',
  stuck: 'M8 2 14.6 13.6H1.4zM8 6.2v3.6M8 11.8v.1',
  ci_wait: 'M8 1.8a6.2 6.2 0 1 0 0 12.4A6.2 6.2 0 0 0 8 1.8zM8 4.4V8l2.4 1.6',
  dropped: 'M4 4l8 8M12 4l-8 8',
}
export const TWICE_MS = 800                            // a second click this soon belongs to the first one
const SHIFT_MS = 500                            // a button that moved this short ago is not what the person aimed at
const NAMED = 6                                 // so many are named, the rest is counted
const BAR = ['done', 'stuck', 'decision', 'answered', 'ci_wait', 'checking', 'building', 'open']

export const Mark = ({ of }) => html`<svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.6"
  stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d=${MARKS[of]} stroke-dasharray=${of === 'open' ? '2.2 2.6' : undefined} />${of === 'building' ? html`<path d="M8 1.8a6.2 6.2 0 0 1 0 12.4z" fill="currentColor" stroke="none" />` : null}</svg>`
export const State = ({ of }) => html`<span class=${`dlg-state is-${of}`}><${Mark} of=${of} />${T().delegations.state[of]}</span>`

/** What somebody else wrote (a title, a name, a description), kept from turning the text around it when it runs the other way */
export const isolated = x => html`<bdi>${x}</bdi>`

/** A text of ours with {ids}, {title} and the like filled in by `put` */
export function Said({ words, put }) {
  return words.split(/(\{\w+\})/).map((w, i) => html`<${Keep} key=${i}>${put[w.slice(1, -1)] ?? w}<//>`)
}
export const Keep = ({ children }) => children
export const bold = x => html`<b>${isolated(x)}</b>`
export const Dots = ({ list }) => list.filter(Boolean).map((x, i) => html`<${Keep} key=${i}>${i ? ' · ' : ''}${x}<//>`)

const dayWord = ms => formatDay(isoDate(ms), language())
const rowKeyOf = el => { for (let n = el; n; n = n.parentNode) { const k = n.getAttribute?.('data-row'); if (k) return k } return null }
const within = (el, cls) => { for (let n = el; n; n = n.parentNode) if (` ${n.getAttribute?.('class') ?? ''} `.includes(` ${cls} `)) return true; return false }

/** What would stay open if this project were closed: [{kind, n, names}], as the server lists it (delegations.py close_of,
 *  `_more` counts what it left out). A part goes by what it delivers. An inbox that did not answer is `unknown`, a list
 *  of parts that does not hold is `unread`, `there` are sessions that may be at it, and `next` is the task's own note on what comes next */
export function staysOpen(card) {
  const x = card.close
  if (!x) return []
  const what = new Map(card.parts.map(p => [p.id, p.what]))
  const some = (kind, name = y => y) => (x[kind].length ? [{ kind, n: x[kind].length + (x[`${kind}_more`] ?? 0), names: x[kind].map(name).filter(Boolean) }] : [])
  return [...(x.unread ? [{ kind: 'unread', n: 0, names: [] }] : []), ...some('parts', id => what.get(id)), ...some('there', y => y.name), ...(x.next ? [{ kind: 'next', n: 1, names: [x.next] }] : []), ...some('steps'), ...(x.items === null ? [{ kind: 'unknown', n: 0, names: [] }] : some('items', y => y.summary)), ...some('pulls')]
}

// what the question before a start is about: it changed when this did
export const goSaw = card => `${card.go_on?.how}/${card.next_said ?? ''}/${card.next?.[0] ?? ''}`

/** What the person did on this page, kept outside the rows, since a closed project leaves the list: `left` by key (a
 *  project's, or seen/<id>) is what stands in its place until the page is left, `sure` the one question that is open (to
 *  close, or to go on), `told` why something did not happen, `went` a project that goes on, `msg` the message to a tab as
 *  it is typed, with the tab its card named when the field was opened. Every click passes `stray` first */
export function useSteps(data, c, root) {
  const [left, setLeft] = useState({})
  const [sure, setSure] = useState(null)
  const [told, setTold] = useState({})
  const [went, setWent] = useState({})
  const [skipped, setSkipped] = useState([])    // what "Close all" left out, by key
  const [msg, setMsg] = useState({})
  const [off, setOff] = useState({})            // sessions said not to work on a project, by its key and theirs, with the undo
  const [open, setOpen] = useState({})          // opened rows and unfolded finished parts, by key
  const now = useRef({})                        // as last drawn, for what goes on after an answer
  now.current = { left, data, msg }
  const sending = useRef(new Set())             // a second click before the page was drawn again
  const want = useRef(null)                     // where the focus goes after the next drawing: [attribute, value, row]
  const last = useRef({ at: 0 })
  const spots = useRef(new Map())               // where each group of buttons stood, and when it moved
  const changed = useRef(0)                     // when the open question got other words

  const at = globalThis.document?.activeElement
  const had = root.current?.contains?.(at) && at !== root.current && !within(at, 'drawer') ? { el: at, key: rowKeyOf(at), u: at.getAttribute?.('data-u') } : null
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
    const find = (name, value, row = null) => all(`[${name}]`).find(x => x.getAttribute(name) === value && (!row || rowKeyOf(x) === row))
    const to = want.current
    want.current = null
    if (to && find(...to)) { find(...to).focus?.(); return }
    // what had the focus is gone or was moved: it goes to its place, unless the person is elsewhere by now
    const is = document.activeElement
    if (!had || (is && is !== document.body)) return
    const place = el.contains(had.el) ? had.el : (had.key && ((had.u && find('data-u', had.u, had.key)) || (find('data-left', had.key) ?? find('data-said', had.key) ?? find('data-head', had.key)))) || find('data-head', 'page')
    place?.focus?.({ preventScroll: true })
  })

  // what is back on the list after it had left was taken back elsewhere; what left while its question was open says so
  const keys = [...data.cards.map(x => x.key), ...[...data.seen, ...data.ended].map(x => `seen/${x.id}`)]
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
    // a message half written keeps its words where its card was
    const lost = Object.entries(msg).filter(([k, m]) => m.open && m.text.trim() && !has.has(k) && !left[k])
    if (lost.length) setLeft(x => ({ ...x, ...Object.fromEntries(lost.map(([k, m]) => [k, { ...m.place, how: 'away', gone: true, undo: [] }])) }))
  }, [listed, left, sure, went, msg, data])
  // the words of the open question changed under the reader: it says so, and a click right then counts for nothing
  const asked = sure && data.cards.find(x => x.key === sure.key)
  const saw = asked ? (sure.kind === 'go' ? goSaw(asked) : asked.close?.saw ?? null) : undefined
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
  const write = (key, x) => setMsg(all => ({ ...all, [key]: { ...all[key], ...x } }))
  const ask = (kind, card, place, saw) => { tell(card.key, null); setSure({ kind, key: card.key, saw, place }) }
  const start = async (card, place) => {
    if (sending.current.has(card.key)) return
    sending.current.add(card.key)
    setSure(x => (x?.key === card.key ? null : x))
    setWent(x => ({ ...x, [card.key]: { ...place, busy: true } }))
    const { ok, why } = (await c.projectCoordinator(card.slug, card.next_said ?? '')) ?? {}
    sending.current.delete(card.key)
    if (!ok) tell(card.key, why)
    setWent(x => { const { [card.key]: g, ...rest } = x; return ok ? { ...rest, [card.key]: { ...g, busy: false } } : rest })
  }
  return {
    left, sure, told, went, skipped, open, stray, msg, off,
    isNow: key => data.cards.some(x => x.key === key && x.band === 'now'),
    flip(key, e) { if (!stray(e)) setOpen(x => ({ ...x, [key]: !x[key] })) },
    /** Closes a project at once, or asks first where something would stay open */
    close(card, place, e) {
      if (stray(e)) return
      if (sure?.key === card.key && sure.kind === 'close') { setSure(null); return }
      if (staysOpen(card).length) { ask('close', card, place, card.close.saw); return }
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
    async closeAll(cards, e) {
      if (stray(e)) return
      const clear = cards.filter(x => !staysOpen(x).length)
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
    /** Starts the coordinator; a project that says itself what comes next is asked about once */
    goOn(card, place, e) {
      if (stray(e)) return
      if (sure?.key === card.key && sure.kind === 'go') setSure(null)
      else if (card.next_said) ask('go', card, place, goSaw(card))
      else { want.current = ['data-head', card.key]; start(card, place) }
    },
    goSure(card, e) {
      if (stray(e) || Date.now() - changed.current < TWICE_MS) return
      want.current = ['data-head', card.key]
      start(card, sure.place)
    },
    /** Opens the field for a message to this tab; the words of an earlier one are still in it */
    message(key, tab, place, e) {
      if (stray(e)) return
      want.current = ['data-u', 'project-message-text', key]
      write(key, { text: '', ...now.current.msg[key], open: true, note: null, said: null, tab: { ref: tab.ref, name: tab.name }, place })
    },
    type: (key, words) => write(key, { text: words, note: null }),
    fold(key, keep) { want.current = ['data-u', 'project-message', key]; write(key, { open: false, note: null, ...(keep ? {} : { text: '' }) }) },
    /** Sends it to the tab that was named when the field was opened, by its name, so a tab that is another one by now
     *  refuses it. The page says that it was sent, never what came of it, and keeps the words of what was not */
    async post(key, e) {
      if (e && stray(e)) return
      const m = now.current.msg[key]
      if (!m?.text.trim() || sending.current.has(`msg/${key}`)) return
      sending.current.add(`msg/${key}`)
      want.current = ['data-u', 'project-message-text', key]       // the button goes busy, which drops the focus
      write(key, { sending: true, note: null })
      const { verb, args } = replySend(m.tab, m.text.trim())
      const res = await c.reply(verb, args)
      sending.current.delete(`msg/${key}`)
      const lost = !res || ['network', 'timeout'].includes(res.error?.code)
      write(key, res?.ok ? { sending: false, open: false, text: '', said: m.tab.name } : { sending: false, note: lost ? T().delegations.msg.unsure : res.error ? errorText(res.error, T()) : res.note })
    },
    /** This session has nothing to do with this project: nothing is held up by it any more, and an undo stays */
    async notHere(card, x, name, e) {
      const k = `${card.key}/${x.id}`
      if (stray(e) || sending.current.has(k)) return
      sending.current.add(k)
      want.current = ['data-off', k]
      setOff(all => ({ ...all, [k]: { name, busy: true, undo: [], why: null } }))
      const res = await c.projectNotHere(x.sid, card.slug)
      sending.current.delete(k)
      setOff(all => ({ ...all, [k]: { name, busy: false, undo: res.undo, why: res.why } }))
    },
    async hereAgain(k, e) {
      if (stray(e) || sending.current.has(k)) return
      sending.current.add(k)
      setOff(all => ({ ...all, [k]: { ...all[k], busy: true } }))
      const ok = await c.projectUndo(off[k].undo)
      sending.current.delete(k)
      setOff(all => { const { [k]: g, ...rest } = all; return ok ? rest : { ...rest, [k]: { ...g, busy: false, why: T().delegations.close.notBack } } })
    },
    show(key, e) {
      if (stray(e)) return
      const el = [...(root.current?.querySelectorAll?.('[data-head]') ?? [])].find(x => x.getAttribute('data-head') === key)
      el?.scrollIntoView?.({ block: 'center' })
      el?.focus?.()
    },
  }
}

// how an open pull request's words are marked; what needs nobody has no dot
export const PULL_DOT = { conflict: 'danger', failing: 'danger', cancelled: 'warning', not_started: 'warning' }

/** What the open pull request of a part says, in plain words: [kind, words], a conflict with its target first, then its
 *  CI where the state does not say it already, then how far it is behind its target */
export function pullWords(p) {
  const d = T().delegations
  if (p.github !== 'open') return []
  return [p.conflict ? ['conflict', d.conflict] : null, p.ci && d.ci[p.ci] && !['stuck', 'ci_wait'].includes(p.shown) ? [p.ci, d.ci[p.ci === 'passed' && p.required_unknown ? 'passed_unsure' : p.ci]] : null,
    p.behind ? ['behind', d.behind(p.behind)] : null].filter(Boolean)
}

/** What stands under a part: who works on it, what it waits for, and what its pull request says */
function Foot({ p }) {
  const d = T().delegations
  const rows = [p.agents.length ? html`<${Dot} token="success" pulse />${d.agents(p.agents.length)}` : null,
    p.state === 'open' && !p.agents.length ? (p.waits_for.length ? d.waitsFor(p.waits_for.length) : d.canStart) : null,
    p.held ? heldWord(p.held) : null, p.answer ? d.given[p.answer] : null,
    ...pullWords(p).map(([kind, words]) => html`${PULL_DOT[kind] ? html`<${Dot} token=${PULL_DOT[kind]} />` : null}<span data-pull=${kind}>${words}</span>`)].filter(Boolean)
  return rows.length ? html`<span class="dlg-feet">${rows.map((x, i) => html`<span class="dlg-foot" key=${i}>${x}</span>`)}</span>` : null
}

export const heldWord = h => (h.until ? T().delegations.held.until(formatDay(h.until, language())) : T().delegations.held.waits)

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

export function Agents({ list, more, s }) {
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

/** The parts of a project: the bar, then one line per open part; the flow draws all of them, the finished ones too */
function Parts({ card, s, c }) {
  const picked = card.parts.find(p => `${card.key}/${p.id}` === s.ui.projectPart)?.id ?? null
  const tile = p => html`<${Tile} key=${p.id} p=${p} at=${`${card.key}/${p.id}`} open=${picked === p.id} c=${c} />`
  const flow = flowOf(card, s)
  return html`<div class="dlg-bar" aria-hidden="true">${BAR.flatMap(st => card.parts.filter(p => p.shown === st).map(p => html`<i key=${p.id} class=${`is-${st}`}></i>`))}</div>
    ${flow ? html`<p class="dlg-count small">${T().delegations.done(card.lines?.done ?? card.done, card.lines?.total ?? card.total)}</p><${Flow} card=${flow} open=${picked} tile=${tile} />` : html`<${Lines} card=${card} s=${s} c=${c} />`}`
}

/** What the flow draws: every part, so its lines show what came of what; null where no part needs another */
const flowOf = (card, s) => (s.ui.projectView === 'flow' && card.edges.length ? card : null)

const Turn = () => html`<span class="dlg-turn" aria-hidden="true"><${Icon} name="chevronRight" size=${18} /></span>`
const Told = ({ words }) => (words ? html`<p class="dlg-broken" role="status">${words}</p>` : null)
const movedWord = (ms, s) => (ms ? (isoDate(ms) === isoDate(s.now || Date.now()) ? T().delegations.movedToday : T().delegations.moved(dayWord(ms))) : null)

/** A look at the tab's screen here, where "To the tab" leaves the page */
const Look = ({ tab, s, c }) => (tab && canTab(s, 'screen') && canTab(s, 'focus') ? html`<${Btn} variant="ghost" title=${tab.name} u="project-look" onClick=${() => c.openTabView(tab.ref)}>${T().delegations.look}<//>` : null)

const takesWords = (tab, s) => tab && canTab(s, 'send') && !['needs-you', 'shell'].includes(tab.state)

/** The words to the tab of a project or a recognised session: what it asks with the answers every tab has (reply.js),
 *  else a field that opens on a click. `quiet`: the row has a button of its own for it; `look`: "Look in" stands here */
function Talk({ k, tab, asks, s, c, h, place, quiet = false, look = false }) {
  const d = T().delegations
  const word = !quiet && !asks && takesWords(tab, s) && !personOf(s)
  const m = h.msg[k]
  const live = tab ? (s.tabs?.tabs ?? []).find(x => x.ref === tab.ref && x.name === tab.name) : null
  return html`${asks && live ? html`<${AskLine} tab=${live} />` : null}
    <${TabReply} tab=${asks ? live : null} s=${s} c=${c} compact noJump />
    ${m?.open ? html`<form class="dlg-msg" onSubmit=${e => { e.preventDefault?.(); h.post(k) }}>
      <label><span class="muted small">${isolated(d.msg.label(m.tab.name))}</span><textarea class="input textarea" rows="2" maxlength=${TAB_MSG_MAX} dir="auto" data-u="project-message-text" readonly=${m.sending} value=${m.text}
        onInput=${e => h.type(k, e.currentTarget.value)}
        onKeyDown=${e => { if (e.isComposing) return; if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); h.post(k) } else if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); h.fold(k, true) } }}></textarea></label>
      ${m.note ? html`<p class="dlg-broken" role="alert">${isolated(m.note)}</p>` : null}
      <div class="btn-row" data-spot=${`msg/${k}`}><${Btn} variant="primary" busy=${m.sending} disabled=${!m.text.trim()} u="project-message-send" onClick=${e => h.post(k, e)}>${d.send}<//>
        <${Btn} variant="ghost" disabled=${m.sending} u="project-message-cancel" onClick=${() => h.fold(k, false)}>${d.cancel}<//></div></form>`
      : html`${m?.said ? html`<p class="dlg-said muted small" role="status" tabindex="-1" data-said=${k}>${isolated(d.msg.sent(m.said))}</p>` : null}
        ${word || (look && tab) ? html`<div class="btn-row dlg-talk" data-spot=${`talk/${k}`}>${word ? html`<${Btn} variant="ghost" title=${tab.name} u="project-message" onClick=${e => h.message(k, tab, place, e)}>${d.msg.open}<//>` : null}${look ? html`<${Look} tab=${tab} s=${s} c=${c} />` : null}</div>` : null}`}`
}

/** The one question of a card, in its place: before a project with something open is closed, with all that stays open,
 *  or before the coordinator of one that says itself what comes next is started */
function Sure({ card, h }) {
  const d = T().delegations
  if (h.sure?.key !== card.key) return null
  if (h.sure.kind === 'go') {
    const can = card.go_on?.how === 'start' || card.start
    return html`<div class="dlg-sure" role="alert">${h.sure.changed && can ? html`<p>${d.close.changed}</p>` : null}
      ${can ? html`<${GoWords} card=${card} />` : html`<p>${d.go.busy}</p>`}
      <div class="btn-row" data-spot=${`sure/${card.key}`}>${can ? html`<${Btn} variant="primary" u="project-go-sure" onClick=${e => h.goSure(card, e)}>${d.go.start}<//>` : null}
        <${Btn} variant="ghost" u="project-close-not" onClick=${e => h.keep(card.key, e)}>${d.cancel}<//></div></div>`
  }
  const list = staysOpen(card)
  return html`<div class="dlg-sure" role="alert">
    ${h.sure.changed ? html`<p>${d.close.changed}</p>` : null}
    ${!card.close ? html`<p>${d.close.busy}</p>` : !list.length ? html`<p>${d.close.clear}</p>` : html`<p>${d.close.still}</p>
      <ul>${list.map(x => html`<li key=${x.kind}>${d.stays[x.kind](x.n)}${x.names.length ? html`: ${x.names.slice(0, NAMED).map((n, i) => html`<${Keep} key=${i}>${i ? ', ' : ''}${isolated(d.quoted(n))}<//>`)}${x.n > Math.min(x.names.length, NAMED)
        ? ` ${d.moreAgents(x.n - Math.min(x.names.length, NAMED))}` : ''}` : null}</li>`)}</ul><p>${d.close.sure}</p>`}
    <div class="btn-row" data-spot=${`sure/${card.key}`}>${card.close ? html`<${Btn} variant="primary" u="project-close-sure" onClick=${e => h.surely(card, e)}>${list.length ? d.close.anyway : d.close.close}<//>` : null}
      <${Btn} variant="ghost" u="project-close-not" onClick=${e => h.keep(card.key, e)}>${d.cancel}<//></div></div>`
}

/** The part that could start next */
export const nextOf = card => card.parts.find(p => p.id === card.next?.[0])

/** What a start is about: the task's note on what comes next, the part that could start, and the question */
export function GoWords({ card }) {
  const d = T().delegations
  return html`${card.next_said ? html`<p>${d.go.said} ${isolated(d.quoted(card.next_said))}</p>` : null}${nextOf(card) ? html`<p>${d.nextPart} ${isolated(d.quoted(nextOf(card).what))}</p>` : null}<p>${d.go.sure}</p>`
}

/** What stands where a project or a recognised session was: on its way out, gone with its Undo, or gone elsewhere */
function Left({ k, g, h }) {
  const d = T().delegations
  const words = g.busy ? html`<${Spinner} /> ${g.back ? d.close.back : d.close.closing} <span class="muted">${isolated(g.title)}</span>`
    : g.how === 'away' ? html`<b>${isolated(g.title)}</b> <span class="muted">${k.startsWith('seen/') ? d.found.away : d.close.away}</span>`
    : g.how === 'hide' ? html`${isolated(d.quoted(g.title))} ${d.found.gone}` : html`<b>${d.close.closed}</b> <span class="muted">${isolated(g.title)}</span>`
  return html`<div class="dlg-left" data-row=${k} data-spot=${`left/${k}`}><span role="status" tabindex="-1" data-left=${k}>${words}${g.failed ? html` ${d.close.notBack}` : null}${h.msg[k]?.text ? html`<span class="dlg-out muted">${d.kept} ${isolated(h.msg[k].text)}</span>` : null}</span>
    ${!g.busy && g.undo.length ? html`<${Btn} variant="ghost" u="project-left-undo" onClick=${e => h.undo([k], e)}>${d.undo}<//>` : null}</div>`
}

function Card({ card, s, c, h, place }) {
  const d = T().delegations
  const count = st => card.parts.filter(p => p.shown === st).length
  const agents = [...card.parts.flatMap(p => p.agents), ...card.agents]
  const asks = staysOpen(card).length > 0
  const meta = [card.asks ? d.asksHere(card.asks) : card.waits_you?.length ? d.asksHere(card.waits_you.length) : null, card.tab_asks ? html`<${Warn}>${d.asksInTab}<//>` : null, count('stuck') ? d.stuckHere(count('stuck')) : null,
    card.stream ? d.stream : null, card.tab?.workspace ? html`${d.workspace} ${isolated(card.tab.workspace)}` : null, movedWord(card.quiet_since_ms, s)]
  return html`<section class=${`panel panel-pad dlg-card${!card.problem && !card.unsplit && flowOf(card, s) ? ' is-wide' : ''}`} data-row=${card.key} aria-labelledby=${titleId(card)}>
    <div class="dlg-card-head"><div><h4 class="dlg-title" id=${titleId(card)} tabindex="-1" data-head=${card.key}>${isolated(card.title)}</h4><p class="muted small"><${Dots} list=${meta} /></p></div>
      <div class="btn-row" data-spot=${card.key}>${card.close && !personOf(s) ? html`<${Btn} variant="ghost" u="project-close" onClick=${e => h.close(card, place, e)}>${asks ? d.close.ask : d.close.close}<//>` : null}
      <${Look} tab=${card.tab} s=${s} c=${c} />${card.tab ? html`<${Btn} title=${card.tab.name} u="project-tab" onClick=${() => jumpToTab(s, c, card.tab.ref)}>${T().btnToTab}<//>` : null}</div></div>
    <${Told} words=${h.told[card.key]} /><${Sure} card=${card} h=${h} />
    <${StatusOpen} card=${card} />
    <${Inside} card=${card} s=${s} c=${c} h=${h} />
    ${card.running ? html`<${Agents} list=${agents} more=${card.more_agents} s=${s} />` : card.unsplit || !s.projects.data.sources.sessions ? null : html`<p class="muted small dlg-now">${d.noAgent}</p>`}
    ${card.no_close ? html`<p class="muted small">${d.noClose[card.no_close]}</p>` : null}
    ${card.failed ? html`<p class="dlg-broken" role="status">${d.startFailed} ${isolated(card.failed)}</p>` : null}
    <${There} card=${card} s=${s} c=${c} h=${h} />
    ${card.unseen ? html`<${Unseen} card=${card} s=${s} c=${c} />` : null}
    ${card.gone ? html`<p class="dlg-start dlg-gone small" role="status" data-spot=${`start/${card.key}`}><${Warn}>${d.lost.title}<//> <span class="muted">${d.lost.since(atWord(card.gone.since_ms, s))}</span>
      ${card.start && !personOf(s) ? html`<${Btn} variant="primary" busy=${!!h.went[card.key]?.busy} u="project-resume" onClick=${e => h.goOn(card, place, e)}>${d.lost.resume}<//>` : null}</p>`
      : card.start ? html`<p class="dlg-start muted small" data-spot=${`start/${card.key}`}>${card.unsplit ? d.unsplit.nobody : d.noCoordinator} <${Btn} busy=${!!h.went[card.key]?.busy} u="project-coordinator" onClick=${e => h.goOn(card, place, e)}>${d.startCoordinator}<//></p>` : null}
    <${Still} card=${card} s=${s} />
    <${Accept} card=${card} />
    <${Talk} k=${card.key} tab=${card.tab} asks=${card.tab_asks} s=${s} c=${c} h=${h} place=${place} />
  </section>`
}

/** Nobody tied is there, but a session tied to nothing works and may be the coordinator: no start, the way to its tab */
function Unseen({ card, s, c }) {
  const d = T().delegations
  const [sure, setSure] = useState(false)
  const [busy, setBusy] = useState(false)
  const [why, setWhy] = useState(null)
  const names = card.unseen.map(x => x.name).join(', ')
  const go = async () => {          // "Start anyway", confirmed with exactly these names (actions_work.py v_coordinator_start anyway)
    setBusy(true)
    const res = (await c.projectCoordinator(card.slug, card.next_said ?? '', card.anyway)) ?? {}
    setBusy(false); setSure(false); setWhy(res.ok ? null : res.why ?? null)
  }
  return html`<div class="dlg-there dlg-unseen small" role="status" data-spot=${`unseen/${card.key}`}><p><${Warn}>${d.lost.unseen}<//> <span class="muted">${d.lost.maybe}</span></p>
    <ul>${card.unseen.map(x => html`<li key=${x.id}>${x.tab ? html`<button type="button" class="dlg-link" title=${x.tab.name} data-u="project-unseen-tab" onClick=${() => jumpToTab(s, c, x.tab.ref)}>${isolated(x.name)}</button>` : html`<span>${isolated(x.name)}</span>`}
      <${Btn} size="sm" variant="ghost" u="project-unseen-not" onClick=${() => c.act('session_unlink', { session: x.sid, slug: card.slug })}>${d.lost.notThis}<//></li>`)}</ul>
    ${card.anyway && !sure ? html`<div class="btn-row"><${Btn} size="sm" variant="secondary" u="project-anyway" onClick=${() => setSure(true)}>${d.lost.anyway}<//></div>` : null}
    ${card.anyway && sure ? html`<div class="dlg-sure" role="alert"><p>${d.lost.sure(names)}</p><div class="btn-row">
      <${Btn} variant="primary" busy=${busy} u="project-anyway-sure" onClick=${go}>${d.lost.go}<//><${Btn} variant="ghost" onClick=${() => setSure(false)}>${d.cancel}<//></div></div>` : null}
    ${why ? html`<p class="dlg-said">${why}</p>` : null}</div>`
}

/** The time of the day it was, today; the day before that */
const sinceAt = (ms, s) => (isoDate(ms) === isoDate(s.now || Date.now()) ? clockTime(ms) : dayWord(ms))
const atWord = (ms, s) => (isoDate(ms) === isoDate(s.now || Date.now()) ? T().delegations.still.at(clockTime(ms)) : T().delegations.still.on(dayWord(ms)))

/** A project where nothing moved for a while and nothing waits for the person: since when, and what it waits for */
export function Still({ card, s, row = false }) {
  const d = T().delegations
  const x = card.still
  if (!x) return null
  const w = x.waits
  const what = w ? html` <span class="muted"><${Said} words=${d.still.waits[w.kind]} put=${{ ids: w.parts ? bold(w.parts.map(id => card.parts.find(p => p.id === id)?.what ?? id).join(', ')) : null, text: w.text ? isolated(d.quoted(w.text)) : null }} /></span>` : null
  return html`<p class=${`dlg-still small${row ? ' dlg-row-told' : ''}`} role="status" data-still=${card.key}><${Warn}>${d.still.since(sinceAt(x.since_ms, s))}<//>${what}</p>`
}

/** Who is perhaps at it already, so that nothing is started beside them: each with the way to the tab, and "Not here",
 *  whose undo stands in its place until the page is left */
function There({ card, s, c, h }) {
  const d = T().delegations
  const mine = !personOf(s)
  const off = Object.entries(h.off).filter(([k]) => k.startsWith(`${card.key}/`))
  const here = card.there.filter(x => !h.off[`${card.key}/${x.id}`])
  if (!here.length && !off.length) return null
  return html`<div class="dlg-there small" data-spot=${`there/${card.key}`}>${here.length ? html`<p class="muted" role="status">${d.there}</p>` : null}
    <ul>${here.map(x => html`<li key=${x.id}>${x.tab ? html`<button type="button" class="dlg-link" title=${x.tab.name} data-u="project-there-tab" onClick=${() => jumpToTab(s, c, x.tab.ref)}>${isolated(foundName(x))}</button>` : html`<span>${isolated(foundName(x))}</span>`}
        ${x.sid && mine ? html`<${Btn} variant="ghost" u="project-there-not" label=${d.notHere.label(foundName(x))} onClick=${e => h.notHere(card, x, foundName(x), e)}>${d.notHere.button}<//>` : null}</li>`)}
      ${off.map(([k, g]) => html`<li key=${k}><span class="muted" role="status" tabindex="-1" data-off=${k}>${g.busy ? html`<${Spinner} /> ` : null}${g.why ? isolated(g.why) : isolated(d.notHere.done(g.name))}</span>
        ${!g.busy && g.undo.length ? html`<${Btn} variant="ghost" u="project-there-undo" onClick=${e => h.hereAgain(k, e)}>${d.undo}<//>` : null}</li>`)}</ul></div>`
}

const titleId = card => `dlg-${card.key.replace('/', '-')}`

/** What a card and an opened row hold: why the list cannot be read, that there is none yet, or the parts */
function Inside({ card, s, c, h, row = false }) {
  if (card.problem) return html`<p class="dlg-broken" role="note">${T().delegations.broken} ${isolated(card.problem)}</p>`
  return card.unsplit ? html`<${Unsplit} card=${card} c=${c} row=${row} />` : html`<${Parts} card=${card} s=${s} c=${c} />`
}

/** Its status says done while a part of it is open: it stays on the main list and says so */
function StatusOpen({ card }) {
  if (!card.status_open?.length) return null
  const names = card.status_open.map(id => card.parts.find(p => p.id === id)?.what ?? id).join(', ')
  return html`<p class="dlg-still small" role="status" data-status-open=${card.key}><${Warn}><${Said} words=${T().delegations.statusOpen(card.status_open.length)} put=${{ ids: bold(names) }} /><//></p>`
}

/** Its parts are done and its status is review: the person's acceptance is what is left */
function Accept({ card, row = false }) {
  return card.accept ? html`<p class=${`dlg-still small${row ? ' dlg-row-told' : ''}`} role="status" data-accept=${card.key}>${T().delegations.accept}</p>` : null
}

const Warn = ({ children }) => html`<span class="dlg-state is-decision"><${Mark} of="stuck" /><span>${children}</span></span>`

/** A project that rests or is finished: one line, its parts only once it is opened */
function Row({ card, s, c, h, place }) {
  const d = T().delegations
  const rests = card.band === 'resting'
  const open = !!h.open[card.key]
  const stays = staysOpen(card)
  const next = nextOf(card)
  const mine = !personOf(s)
  const byTab = card.go_on?.how === 'tab' && card.tab
  const quiet = card.quiet_since_ms
  const count = card.unsplit || card.problem ? null : d.done(card.done, card.total)
  return html`<li class="dlg-row" data-row=${card.key}><div class="dlg-row-head"><div class="dlg-row-text"><h4 class="dlg-row-h"><button type="button" class="dlg-row-open" id=${titleId(card)} data-head=${card.key} data-u="project-row" aria-expanded=${open ? 'true' : 'false'} onClick=${e => h.flip(card.key, e)}><${Turn} /><span>${isolated(card.title)}</span></button></h4>
    <p class="dlg-row-meta">${rests ? html`<span>${[count, card.stream ? d.stream : null, quiet ? d.quiet(dayWord(quiet)) : null].filter(Boolean).join(', ')}</span>`
      : html`<span class="dlg-state is-done"><${Mark} of="done" />${[count, movedWord(quiet, s)].filter(Boolean).join(', ')}</span>`}
      ${card.problem ? html`<${Warn}>${d.unreadable}<//>` : card.unsplit ? html`<span>${d.noParts}</span>` : null}
      ${card.gone ? html`<${Warn}>${d.lost.title}<//>` : card.unseen ? html`<${Warn}>${d.lost.unseen}<//>` : null}
      ${card.next_said ? html`<span>${d.nextSaid} ${isolated(d.quoted(card.next_said))}</span>` : null}${next ? html`<span>${d.nextPart} ${isolated(d.quoted(next.what))}</span>` : null}
      ${stays.filter(x => !['parts', 'next', 'unread', 'there'].includes(x.kind)).map(x => html`<${Warn} key=${x.kind}>${d.stays[x.kind](x.n)}<//>`)}</p></div>
    <div class="btn-row" data-spot=${card.key}>${card.tab ? html`<${Btn} variant=${rests && !card.go_on ? 'secondary' : 'ghost'} title=${card.tab.name} u="project-tab" onClick=${() => jumpToTab(s, c, card.tab.ref)}>${T().btnToTab}<//>` : null}
      ${rests && card.go_on && mine ? html`<${Btn} busy=${!!h.went[card.key]?.busy} u=${byTab ? 'project-message' : 'project-go-on'} onClick=${e => (byTab ? h.message(card.key, card.tab, place, e) : h.goOn(card, place, e))}>${card.gone && !byTab ? d.lost.resume : card.unsplit && !byTab ? d.startCoordinator : d.goOn}<//>` : null}
      ${card.close && mine ? html`<${Btn} variant=${rests ? 'ghost' : 'secondary'} u="project-close" onClick=${e => h.close(card, place, e)}>${stays.length ? d.close.ask : d.close.close}<//>` : null}</div></div>
    ${card.failed ? html`<p class="dlg-broken dlg-row-told" role="status">${d.startFailed} ${isolated(card.failed)}</p>` : null}
    <${Still} card=${card} s=${s} row />
    <${Accept} card=${card} row />
    ${card.status_open?.length ? html`<div class="dlg-row-told"><${StatusOpen} card=${card} /></div>` : null}
    ${card.unseen ? html`<div class="dlg-row-told"><${Unseen} card=${card} s=${s} c=${c} /></div>` : null}
    ${h.told[card.key] ? html`<div class="dlg-row-told"><${Told} words=${h.told[card.key]} /></div>` : null}
    <${There} card=${card} s=${s} c=${c} h=${h} />
    ${card.no_close ? html`<p class="muted small dlg-row-told">${d.noClose[card.no_close]}</p>` : null}
    <${Sure} card=${card} h=${h} />
    ${open ? html`<div class="dlg-row-body"><${Inside} card=${card} s=${s} c=${c} h=${h} row /></div>` : null}
    <div class="dlg-row-talk"><${Talk} k=${card.key} tab=${card.tab} asks=${card.tab_asks} s=${s} c=${c} h=${h} place=${place} quiet=${!open || !!byTab} look=${open} /></div></li>`
}

/** How long ago, within a day; the day itself before that */
const sinceWord = (ms, s, within, on) => { const gone = Math.max(0, (s.now || Date.now()) - ms); return gone < 86400000 ? within(duration(gone)) : on(dayWord(ms)) }

/** What is said of a recognised session: how long it is at it, and which task it seems to work on, which can be wrong */
function foundMeta(x, s) {
  const d = T().delegations
  const now = s.now || Date.now()
  return [x.tab?.workspace ? html`${d.workspace} ${isolated(x.tab.workspace)}` : x.workspace ? html`${d.workspace} ${isolated(x.workspace)}` : x.project ? isolated(x.project) : null,
    x.started_ms ? sinceWord(x.started_ms, s, d.found.started, d.found.startedOn) : null,
    x.tab_asks ? html`<${Warn}>${d.asksInTab}<//>` : x.quiet_since_ms ? d.quietFor(duration(Math.max(0, now - x.quiet_since_ms))) : x.running ? d.agents(x.running) : d.found.works]
}
const foundName = x => x.tab?.name ?? x.name

function FoundActs({ x, s, c, h, place, tab = false }) {
  const d = T().delegations
  return html`<div class="btn-row" data-spot=${`seen/${x.id}`}>${tab && x.tab ? html`<${Btn} variant="ghost" title=${x.tab.name} u="project-loose-tab" onClick=${() => jumpToTab(s, c, x.tab.ref)}>${T().btnToTab}<//>` : null}
    ${x.sid && !personOf(s) ? html`<${Btn} u="project-from-session" onClick=${e => { if (!h.stray(e)) c.projectForm(x.sid, { name: foundName(x), area: x.tab?.workspace ?? x.workspace, goal: x.goal, ended: !!x.ended_ms }) }}>${d.found.keep}<//>
      <${Btn} variant="ghost" u="project-hide" onClick=${e => h.hide(x, place, e)}>${d.found.not}<//>` : null}</div>`
}

const Task = ({ x }) => (x.task ? html`<p class="muted small dlg-note">${x.ended_ms ? T().delegations.ended.task : T().delegations.found.task} ${isolated(x.task.title)}</p>` : null)

/** Work without a project that the server recognised, while somebody is at it */
function Found({ x, s, c, h, place }) {
  const d = T().delegations
  const key = `seen/${x.id}`
  return html`<section class="panel panel-pad dlg-found" data-row=${key} aria-labelledby=${`dlg-seen-${x.id}`}>
    <div class="dlg-card-head"><div><h4 class="dlg-title" id=${`dlg-seen-${x.id}`} tabindex="-1" data-head=${key}>${isolated(foundName(x))}</h4>
      <p class="muted small dlg-meta"><span class="chip">${d.found.chip}</span><span><${Dots} list=${foundMeta(x, s)} /></span></p><${Task} x=${x} /></div>
      ${x.tab ? html`<div class="btn-row"><${Look} tab=${x.tab} s=${s} c=${c} /><${Btn} title=${x.tab.name} u="project-loose-tab" onClick=${() => jumpToTab(s, c, x.tab.ref)}>${T().btnToTab}<//></div>` : null}</div>
    ${x.running ? html`<${Agents} list=${x.agents} more=${x.more_agents} s=${s} />` : null}
    <${Told} words=${h.told[key]} /><${FoundActs} x=${x} s=${s} c=${c} h=${h} place=${place} /><${Talk} k=${key} tab=${x.tab} asks=${x.tab_asks} s=${s} c=${c} h=${h} place=${place} /></section>`
}

/** What a session began with, in an opened row */
const Began = ({ x }) => html`<div class="dlg-row-body"><p class="dlg-goal">${x.goal ? html`<span class="muted">${T().delegations.ended.first}</span> ${isolated(x.goal)}` : html`<span class="muted">${T().delegations.ended.none}</span>`}</p></div>`

/** A recognised session that rests: opened it says what it began with, and takes a message */
function FoundRow({ x, s, c, h, place }) {
  const d = T().delegations
  const key = `seen/${x.id}`
  const open = !!h.open[key]
  return html`<li class="dlg-row" data-row=${key}><div class="dlg-row-head"><div class="dlg-row-text"><h4 class="dlg-row-h"><button type="button" class="dlg-row-open" data-head=${key} data-u="project-row" aria-expanded=${open ? 'true' : 'false'} onClick=${e => h.flip(key, e)}><${Turn} /><span>${isolated(foundName(x))}</span></button></h4>
      <p class="dlg-row-meta"><span class="chip">${d.found.chip}</span><span><${Dots} list=${foundMeta(x, s)} /></span></p><${Task} x=${x} /></div>
    <${FoundActs} x=${x} s=${s} c=${c} h=${h} place=${place} tab /></div>
    ${h.told[key] ? html`<div class="dlg-row-told"><${Told} words=${h.told[key]} /></div>` : null}
    ${open ? html`<${Began} x=${x} />` : null}
    <div class="dlg-row-talk"><${Talk} k=${key} tab=${x.tab} asks=${x.tab_asks} s=${s} c=${c} h=${h} place=${place} quiet=${!open} look=${open} /></div></li>`
}

/** Sessions that ended and never became a project, behind one line */
function Ended({ list, reading, s, c, h }) {
  const d = T().delegations
  const open = !!h.open.ended
  const rows = lined('ended', list.map(x => ({ x, key: `seen/${x.id}`, title: x.name })), h, ({ x, key }, place) => html`<li class="dlg-row" key=${key} data-row=${key}><div class="dlg-row-head"><div class="dlg-row-text"><h4 class="dlg-row-h"><button type="button" class="dlg-row-open" data-head=${key} data-u="project-row" aria-expanded=${h.open[key] ? 'true' : 'false'} onClick=${e => h.flip(key, e)}><${Turn} /><span>${isolated(x.name)}</span></button></h4>
      <p class="dlg-row-meta"><span>${sinceWord(x.ended_ms, s, d.ended.ago, d.ended.on)}</span></p><${Task} x=${x} /></div><${FoundActs} x=${x} s=${s} c=${c} h=${h} place=${place} /></div>
    ${h.told[key] ? html`<div class="dlg-row-told"><${Told} words=${h.told[key]} /></div>` : null}
    ${h.open[key] ? html`<${Began} x=${x} />` : null}</li>`)
  if (!rows.length) return reading ? html`<li class="dlg-row"><p class="muted small dlg-reading" role="status">${d.ended.reading}</p></li>` : null
  return html`<li class="dlg-row" data-row="ended"><div class="dlg-row-head"><button type="button" class="dlg-row-open dlg-ended-open" data-head="ended" data-u="project-ended" aria-expanded=${open ? 'true' : 'false'} onClick=${e => h.flip('ended', e)}><${Turn} /><span>${d.ended.title(list.filter(x => !h.left[`seen/${x.id}`]).length)}</span></button></div>
    ${open ? html`<ul class="dlg-ended">${rows}</ul>` : null}</li>`
}

/** The rows of a band with what left it in its old place: `draw(x, place)` for one that is there */
function lined(band, list, h, draw) {
  const here = list.filter(x => !h.left[x.key])
  const out = here.map((x, i) => draw(x, { band, at: i, title: x.title }))
  const gone = [...Object.entries(h.left).filter(([, g]) => g.band === band && !g.many).map(([k, g]) => ({ k, at: g.at, line: html`<${Left} k=${k} g=${g} h=${h} />` })),
    ...Object.entries(h.went).filter(([k, g]) => g.band === band && band !== 'now' && h.isNow(k)).map(([k, g]) => ({ k: `went/${k}`, at: g.at, line: html`<${Went} k=${k} g=${g} h=${h} />` }))]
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
export function Bands({ data, s, c, h }) {
  const d = T().delegations
  const of = band => ({ cards: data.cards.filter(x => x.band === band), seen: data.seen.filter(x => x.band === band).map(x => ({ x, key: `seen/${x.id}`, title: foundName(x) })) })
  const now = of('now')
  const resting = of('resting')
  const finished = of('finished')
  const inNow = lined('now', [...now.cards, ...now.seen], h, (x, place) => (x.x ? html`<${Found} key=${x.key} x=${x.x} s=${s} c=${c} h=${h} place=${place} />` : html`<${Card} key=${x.key} card=${x} s=${s} c=${c} h=${h} place=${place} />`))
  const row = (x, place) => (x.x ? html`<${FoundRow} key=${x.key} x=${x.x} s=${s} c=${c} h=${h} place=${place} />` : html`<${Row} key=${x.key} card=${x} s=${s} c=${c} h=${h} place=${place} />`)
  const inResting = lined('resting', [...resting.cards, ...resting.seen], h, row)
  const reading = data.sources.ended === false
  const ended = reading || data.ended.length || Object.values(h.left).some(g => g.band === 'ended')
  const inFinished = lined('finished', finished.cards, h, row)
  const still = finished.cards.filter(x => x.close && !h.left[x.key])
  const many = !personOf(s) && still.length > 1 && still.some(x => !staysOpen(x).length)
  const together = Object.values(h.left).some(g => g.many)
  const none = !data.sources.sessions ? d.noSessions : data.cards.length + data.seen.length + data.also.length ? d.idle : d.empty
  return html`<${Band} id="now" sub=${now.seen.some(x => !h.left[x.key]) ? d.nowSub : null}>
      ${inNow.length ? html`<div class="dlg-grid">${inNow}</div>` : html`<p class="muted dlg-none">${none}</p>`}
      ${data.also.length ? html`<p class="muted small dlg-else">${d.also} ${data.also.map((x, i) => html`<${Keep} key=${x.id}>${i ? ', ' : ''}${x.tab ? html`<button type="button" class="dlg-link" title=${x.tab.name} data-u="project-also-tab" onClick=${() => jumpToTab(s, c, x.tab.ref)}>${isolated(foundName(x))}</button>`
        : isolated(foundName(x))}${x.tab?.workspace ?? x.workspace ? html` (${isolated(x.tab?.workspace ?? x.workspace)})` : null}<//>`)}</p>` : null}<//>
    ${inResting.length || ended ? html`<${Band} id="resting"><ul class="panel dlg-rows">${inResting}<${Ended} key="ended" list=${data.ended} reading=${reading} s=${s} c=${c} h=${h} /></ul><//>` : null}
    ${inFinished.length || together ? html`<${Finished} n=${finished.cards.filter(x => !h.left[x.key]).length} open=${!!s.ui.projectFinished || together} flip=${() => c.projectFinished(!s.ui.projectFinished)}
      act=${many ? html`<${Btn} variant="ghost" u="project-close-all" onClick=${e => h.closeAll(still, e)}>${d.close.all}<//>` : null}>
      <ul class="panel dlg-rows"><${Together} key="all" h=${h} cards=${finished.cards} />${inFinished}</ul><//>` : null}`
}

/** What is finished stays off the main list: one toggle with its count opens it, kept like the view (projectFinished).
 *  While a "Close all" says what it did it stays open, so its Undo is in reach */
function Finished({ n, open, flip, act, children }) {
  const d = T().delegations
  return html`<section class="dlg-sec" data-band="finished" aria-labelledby="dlg-sec-finished"><div class="dlg-sec-head" data-spot="band/finished">
    <h3 class="dlg-sec-h" id="dlg-sec-finished"><button type="button" class="dlg-finished-open" data-head="band/finished" data-u="project-finished" aria-expanded=${open ? 'true' : 'false'} onClick=${flip}><${Turn} /><span>${d.band.finished} (${n})</span></button></h3>
    ${open ? act : null}</div>${open ? children : null}</section>`
}

/** Whether somebody is at it, or a coordinator is on its way */
const isRunning = x => (x.sid ? !x.quiet_since_ms : x.at_work || x.starting || x.unsplit === 'splitting')

/** The sentence under the heading. Nothing is said to be so that nobody could read; a tab that asks is no second question
 *  where the project has one already */
export function Headline({ data, h, c }) {
  const d = T().delegations.head
  const all = [...data.cards, ...data.seen.map(x => ({ ...x, key: `seen/${x.id}` }))].filter(x => !h.left[x.key])
  const now = all.filter(isRunning).length
  const count = band => all.filter(x => x.band === band).length
  const waits = data.questions.length + all.filter(x => x.tab_asks && !data.questions.some(q => q.card === x.key)).length
  const words = [now || data.sources.sessions ? d.now(now) : null, count('resting') ? d.resting(count('resting')) : null, count('finished') ? d.finished(count('finished')) : null, waits || data.sources.inbox ? d.waits(waits) : d.unknown].filter(Boolean).join(', ')
  const { inbox: more, closed } = data.beyond ?? {}
  return html`<p class="muted dlg-line">${words[0].toUpperCase() + words.slice(1)}${more ? html`, <button type="button" class="dlg-link" data-u="project-inbox" onClick=${() => c.setPage('briefing')}>${d.inbox(more, waits)}${closed ? `, ${d.closed(closed)}` : ''}</button>` : null}</p>`
}

/** What this page does not cover, so that nobody takes it for everything */
export function Beyond({ x, s, c }) {
  const b = T().delegations.beyond
  if (!x) return null
  const names = x.bridges ?? []
  const said = [x.tasks ? html`${b.tasks(x.tasks)}${x.tasks_doing ? ` (${b.doing(x.tasks_doing)})` : ''}. <button type="button" class="dlg-link" data-u="project-tasks" onClick=${() => c.setPage(filesOn(s) ? FILES_PAGE : 'briefing')}>${b.see}</button>.` : null,
    names.length ? html`${b.bridges} ${isolated(names.slice(0, NAMED).join(', '))}${names.length > NAMED ? ` ${T().delegations.moreAgents(names.length - NAMED)}` : ''}.` : null,
    s.workers && s.workers.status !== 'none' ? html`${b.runs} <button type="button" class="dlg-link" data-u="project-runs" onClick=${() => c.setPage(WORKERS_PAGE)}>${pageTitleOf(s, WORKERS_PAGE)}</button>.` : null].filter(Boolean)
  return said.length ? html`<p class="muted small dlg-line dlg-beyond">${said.map((y, i) => html`<${Keep} key=${i}>${i ? ' ' : ''}${y}<//>`)}</p>` : null
}
