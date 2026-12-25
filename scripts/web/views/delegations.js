// SPDX-License-Identifier: MIT
// The cockpit, the page "Projects": every task with parts that several agents build, as one card. On top what waits
// for the person, one question at a time (it stays until the person moves on), then what contradicts itself, the projects, and the sessions with agents
// that belong to no task. The server put it together (delegations.py, GET /api/delegations); nothing is worked out
// here but where the lines of the flow run. An answer goes through the verbs every inbox item has.
// Styles: delegations.css under .dlg.

import { html, useEffect, useLayoutEffect, useRef, useState } from '../vendor/htm-preact-3.1.1.module.js'
import { T, language } from '../text.js'
import { areaKey, canTab, duration, formatDay, personOf, roundId } from '../logic.js'
import { Segmented } from './detail.js'
import { jumpToTab } from './home.js'
import { Drawer } from './overlays.js'
import { Btn, Dot, Empty, Spinner } from './parts.js'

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
const BAR = ['done', 'stuck', 'decision', 'answered', 'checking', 'building', 'open']

function State({ of }) {
  return html`<span class=${`dlg-state is-${of}`}><svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.6"
    stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d=${MARKS[of]} stroke-dasharray=${of === 'open' ? '2.2 2.6' : undefined} />${of === 'building' ? html`<path d="M8 1.8a6.2 6.2 0 0 1 0 12.4z" fill="currentColor" stroke="none" />` : null}</svg>${T().delegations.state[of]}</span>`
}

/** What somebody else wrote (a title, a name, a description), kept from turning the text around it when it runs the other way */
const isolated = x => html`<bdi>${x}</bdi>`

/** A text of ours with {ids}, {title} and the like filled in by `put` */
function Said({ words, put }) {
  return words.split(/(\{\w+\})/).map((w, i) => html`<${Keep} key=${i}>${put[w.slice(1, -1)] ?? w}<//>`)
}
const Keep = ({ children }) => children
const bold = x => html`<b>${isolated(x)}</b>`
const Dots = ({ list }) => list.filter(Boolean).map((x, i) => html`<${Keep} key=${i}>${i ? ' · ' : ''}${x}<//>`)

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
    p.state === 'open' && !p.agents.length ? (p.waits_for.length ? d.waitsFor(p.waits_for.join(', ')) : d.canStart) : null,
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
function Unsplit({ card, c }) {
  const u = T().delegations.unsplit
  const say = u.say(`work/${card.key}/STATUS.md`)
  if (card.unsplit === 'nobody' && card.start) return null            // the start says it
  return html`<p class="dlg-unsplit" role="status">${u[card.unsplit]}</p>
    ${card.unsplit === 'unaware' ? html`<div class="dlg-say-it"><code>${say}</code><${Btn} icon="copy" u="project-copy" onClick=${() => c.copy(say)}>${u.copy}<//></div>` : null}`
}

function Card({ card, s, c }) {
  const d = T().delegations
  const open = card.parts.find(p => `${card.key}/${p.id}` === s.ui.projectPart)?.id ?? null
  const id = `dlg-${card.key.replace('/', '-')}`
  const count = st => card.parts.filter(p => p.shown === st).length
  const tile = p => html`<${Tile} key=${p.id} p=${p} at=${`${card.key}/${p.id}`} open=${open === p.id} c=${c} />`
  const agents = [...card.parts.flatMap(p => p.agents), ...card.agents]
  const meta = [card.problem || card.unsplit ? null : d.done(card.done, card.total), card.asks ? d.asksHere(card.asks) : null, count('stuck') ? d.stuckHere(count('stuck')) : null,
    card.stream ? d.stream : null, card.tab?.workspace ? html`${d.workspace} ${isolated(card.tab.workspace)}` : null]
  return html`<section class="panel panel-pad dlg-card" aria-labelledby=${id}>
    <div class="dlg-card-head"><div><h3 class="dlg-title" id=${id} tabindex="-1">${isolated(card.title)}</h3><p class="muted small"><${Dots} list=${meta} /></p></div>
      ${card.tab ? html`<${Btn} title=${card.tab.name} u="project-tab" onClick=${() => jumpToTab(s, c, card.tab.ref)}>${T().btnToTab}<//>` : null}</div>
    ${card.problem ? html`<p class="dlg-broken" role="note">${d.broken} ${isolated(card.problem)}</p>` : card.unsplit ? html`<${Unsplit} card=${card} c=${c} />` : html`
      <div class="dlg-bar" aria-hidden="true">${BAR.flatMap(st => card.parts.filter(p => p.shown === st).map(p => html`<i key=${p.id} class=${`is-${st}`}></i>`))}</div>
      ${s.ui.projectView === 'flow' && card.edges.length ? html`<${Flow} card=${card} open=${open} tile=${tile} />`
        : html`<div class="dlg-tiles" role="group" aria-label=${d.parts(card.title)}>${card.parts.map(tile)}</div>`}`}
    ${card.running ? html`<${Agents} list=${agents} more=${card.more_agents} s=${s} />` : card.unsplit ? null : html`<p class="muted small dlg-now">${d.noAgent}</p>`}
    ${card.failed ? html`<p class="dlg-broken" role="status">${d.startFailed} ${isolated(card.failed)}</p>` : null}
    ${card.start ? html`<${Starter} slug=${card.slug} c=${c} words=${card.unsplit ? d.unsplit.nobody : null} />` : null}
  </section>`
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

function Loose({ list, s, c }) {
  const d = T().delegations
  if (!list.length) return null
  return html`<section class="panel panel-pad dlg-loose" aria-labelledby="dlg-loose-head"><h3 class="dlg-title" id="dlg-loose-head">${d.loose}</h3><p class="muted small">${d.looseSub}</p>
    ${list.map(x => html`<div class="dlg-loose-row" key=${x.id}><div class="dlg-card-head"><div><strong>${isolated(x.tab?.name ?? x.name)}</strong>
      <p class="muted small"><${Dots} list=${[x.tab?.workspace ? html`${d.workspace} ${isolated(x.tab.workspace)}` : isolated(x.project), d.agents(x.running)]} /></p></div>
      <div class="btn-row">${x.sid && !personOf(s) ? html`<${Btn} u="project-from-session" onClick=${() => c.projectForm(x.sid, { name: x.tab?.name ?? x.name, area: x.tab?.workspace })}>${d.form.fromSession}<//>` : null}
        ${x.tab ? html`<${Btn} title=${x.tab.name} u="project-loose-tab" onClick=${() => jumpToTab(s, c, x.tab.ref)}>${T().btnToTab}<//>` : null}</div></div>
      <${Agents} list=${x.agents} more=${x.more_agents} s=${s} /></div>`)}</section>`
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
  const t = T()
  const d = t.delegations
  const { data, status, error } = s.projects ?? {}
  // read on opening, when the server says something changed (rev), and after a restart
  useEffect(() => { c.loadDelegations() }, [s.delegations?.rev, s.server?.started_ms])
  // a project the form just made: its card takes the focus, unless the person went on elsewhere
  const made = s.ui.projectMade
  const greeted = useRef(null)
  useEffect(() => {
    if (!made || greeted.current === made || s.ui.projectForm || !data?.cards.some(x => x.key === `tasks/${made}`)) return
    greeted.current = made
    const at = document.activeElement
    if (!at || at === document.body || at.getAttribute?.('data-u') === 'project-new') document.getElementById?.(`dlg-tasks-${made}`)?.focus?.()
    c.projectSeen()
  }, [made, s.ui.projectForm, data])
  if (!data) {
    return html`<div class="col col-page dlg"><section class="panel panel-pad" role="status">${status === 'error' ? html`<p>${d.failed} ${error}</p>
      <${Btn} u="project-retry" onClick=${() => c.loadDelegations()}>${t.retry}<//>` : html`<p class="muted"><${Spinner} /> ${d.loading}</p>`}</section></div>`
  }
  const card = data.cards.find(x => String(s.ui.projectPart ?? '').startsWith(`${x.key}/`))
  const launches = canTab(s, 'launch')
  const part = card?.parts.find(p => `${card.key}/${p.id}` === s.ui.projectPart)
  const notes = [data.sources.inbox ? null : d.noInbox, data.sources.sessions ? null : d.noSessions, data.sources.asking ? d.asking : null].filter(Boolean)
  return html`<div class="col col-page dlg">
    <div class="dlg-top"><div><h2 class="dlg-h">${d.tab}</h2>
      <p class="muted">${[d.head.projects(data.cards.length), d.head.working(data.cards.filter(x => x.at_work).length), d.head.agents(data.running), d.head.waits(data.questions.length)].join(', ')}</p></div>
      <div class="dlg-top-acts">${personOf(s) ? null : html`<${Btn} variant="primary" disabled=${!launches} u="project-new" onClick=${() => c.projectForm('new')}>${d.form.open}<//>`}
      <${Segmented} label=${d.view.label} values=${[['tiles', d.view.tiles], ['flow', d.view.flow]]} current=${s.ui.projectView === 'flow' ? 'flow' : 'tiles'} onPick=${v => c.projectView(v)} u="project-view" /></div></div>
    ${launches || personOf(s) ? null : html`<p class="muted small dlg-nolaunch">${d.form.noLaunch}</p>`}
    ${status === 'error' ? html`<p class="dlg-broken" role="status">${d.failed} ${error}</p>` : null}
    <${Asks} list=${data.questions} answers=${data.answers ?? []} cards=${data.cards} known=${data.sources.inbox} c=${c} />
    <${Odd} cards=${data.cards} />
    ${data.cards.length ? data.cards.map(x => html`<${Card} key=${x.key} card=${x} s=${s} c=${c} />`) : html`<${Empty}>${d.empty}<//>`}
    <${Loose} list=${data.loose} s=${s} c=${c} />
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
    /** Opens the form ('new', or the id of a session with its name and workspace), or closes it with null: what was typed
     *  stays for the next time, unless `drop` names the form to forget. A form makes its id when it is new */
    projectForm(of, { name = '', area = '', drop = null } = {}) {
      if (drop) patch(drop, null)
      if (of && !get().ui.projectDrafts?.[of]) {
        const { boot, ui } = get()
        const place = (boot?.config?.areas ?? []).find(a => areaKey(a) === areaKey(area)) ?? (boot?.config?.areas ?? []).find(a => ui.area && areaKey(a) === areaKey(ui.area))
        patch(of, { id: roundId(), goal: '', released: '', name: String(name ?? '').replace(/\s+/g, ' ').trim().slice(0, 80), area: place ?? '', sending: false, why: null })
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
    /** Takes an answer back, and is done once the page read the question again */
    async projectUndo(list) {
      let ok = true
      for (const u of list) ok = !!(await undo(u)) && ok
      await acts.loadDelegations({ fresh: true })
      return ok
    },
  }
  return acts
}
