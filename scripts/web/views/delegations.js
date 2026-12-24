// SPDX-License-Identifier: MIT
// The cockpit, the page "Projects": every task with parts that several agents build, as one card. On top what waits
// for the person, one question at a time, then what contradicts itself, the projects, and the sessions with agents
// that belong to no task. The server put it together (delegations.py, GET /api/delegations); nothing is worked out
// here but where the lines of the flow run. An answer goes through the verbs every inbox item has.
// Styles: delegations.css under .dlg.

import { html, useEffect, useLayoutEffect, useRef, useState } from '../vendor/htm-preact-3.1.1.module.js'
import { T } from '../text.js'
import { duration } from '../logic.js'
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
  stuck: 'M8 2 14.6 13.6H1.4zM8 6.2v3.6M8 11.8v.1',
  dropped: 'M4 4l8 8M12 4l-8 8',
}
const BAR = ['done', 'stuck', 'decision', 'checking', 'building', 'open']

function State({ of }) {
  return html`<span class=${`dlg-state is-${of}`}><svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.6"
    stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d=${MARKS[of]} stroke-dasharray=${of === 'open' ? '2.2 2.6' : undefined} />${of === 'building' ? html`<path d="M8 1.8a6.2 6.2 0 0 1 0 12.4z" fill="currentColor" stroke="none" />` : null}</svg>${T().delegations.state[of]}</span>`
}

/** A text with {ids} and {title} put in bold */
function Said({ words, ids, title }) {
  return words.split(/(\{ids\}|\{title\})/).map((w, i) => (w === '{ids}' ? html`<b key=${i}>${ids.join(', ')}</b>` : w === '{title}' ? html`<b key=${i}>${title}</b>` : w))
}

/** One question, answered with the verbs of its inbox item. Another one is a click away, answered or not */
function Asks({ list, s, c }) {
  const d = T().delegations
  const [at, setAt] = useState(0)
  const [say, setSay] = useState(null)        // {key, how, text}: the line for a reason or an answer in words
  const field = useRef(null)
  useLayoutEffect(() => { if (say) field.current?.focus?.() }, [say?.key, say?.how])
  if (!list.length) return null
  const i = Math.min(at, list.length - 1)
  const q = list[i]
  const busy = !!s.ui.busy?.[q.key]
  const open = say?.key === q.key ? say : null
  const send = async () => { if (await c.projectAnswer(q.key, open.how, open.text)) setSay(null) }
  const toggle = how => setSay(open?.how === how ? null : { key: q.key, how, text: '' })
  // yes and no only where the question is one; what is the person's alone to do has nothing to approve
  const yes = q.kind === 'decision' && q.gate !== 'only-you'
  return html`<section class="panel panel-pad dlg-ask" aria-labelledby="dlg-ask-head">
    <div class="dlg-label"><h3 class="dlg-label-word" id="dlg-ask-head">${d.asks}</h3>
      ${list.length > 1 ? html`<span class="dlg-dots" aria-hidden="true">${list.map((x, n) => html`<i key=${x.key} class=${n === i ? 'is-now' : ''}></i>`)}</span>` : null}
      <span class="muted">${d.of(i + 1, list.length)} · ${q.title}</span></div>
    <p class="dlg-question">${q.summary}</p>
    ${q.detail ? html`<p class="dlg-why muted">${q.detail}</p>` : null}
    <div class="btn-row">
      ${yes ? html`<${Btn} variant="primary" busy=${busy} title=${d.yesTitle} u="project-yes" onClick=${() => c.projectAnswer(q.key, 'yes', '')}>${d.yes}<//>` : null}
      ${q.kind === 'decision' ? html`<${Btn} busy=${busy} title=${d.noTitle} pressed=${open?.how === 'no'} u="project-no" onClick=${() => toggle('no')}>${d.no}<//>` : null}
      <${Btn} variant=${q.kind === 'question' ? 'primary' : 'secondary'} busy=${busy} pressed=${open?.how === 'words'} u="project-words" onClick=${() => toggle('words')}>${d.answer}<//>
      <${Btn} variant="ghost" u="project-more" onClick=${() => c.openItem(q.key)}>${d.more}<//>
      ${list.length > 1 ? html`<${Btn} variant="ghost" u="project-next" onClick=${() => { setSay(null); setAt((i + 1) % list.length) }}>${d.next}<//>` : null}
    </div>
    ${open ? html`<form class="field-row dlg-say" onSubmit=${e => { e.preventDefault?.(); send() }}>
      <input class="input" type="text" maxlength="1000" ref=${field} value=${open.text} aria-label=${open.how === 'no' ? d.noLabel : d.answerLabel} placeholder=${open.how === 'no' ? d.noLabel : d.answerLabel}
        onInput=${e => setSay({ ...open, text: e.currentTarget.value })} />
      <${Btn} variant="primary" busy=${busy} disabled=${open.how === 'words' && !open.text.trim()} u="project-send" onClick=${send}>${open.how === 'no' ? d.sendNo : d.send}<//>
      <${Btn} variant="ghost" u="project-cancel" onClick=${() => setSay(null)}>${d.cancel}<//>
    </form>` : null}
  </section>`
}

function Odd({ cards }) {
  const d = T().delegations
  const rows = cards.flatMap(x => x.contradictions.map(o => ({ ...o, title: x.title, slug: x.slug })))
  if (!rows.length) return null
  return html`<section class="panel panel-pad dlg-odd" aria-labelledby="dlg-odd-head"><h3 class="dlg-label-word" id="dlg-odd-head">${d.oddTitle}</h3>
    <ul>${rows.map(o => html`<li key=${`${o.slug}/${o.kind}`}><${Said} words=${d.odd[o.kind](o.parts.length)} ids=${o.parts} title=${o.title} />${o.answered?.length
      ? html`<${Said} words=${d.answered} ids=${o.answered} />` : null}${o.red?.length
      ? html`<${Said} words=${d.red(o.red.length)} ids=${o.red} />` : null}</li>`)}</ul></section>`
}

function Tile({ p, at, open, c }) {
  const d = T().delegations
  return html`<button type="button" class=${`dlg-tile is-${p.shown}${open ? ' is-picked' : ''}`} data-part=${p.id} data-u="project-part" aria-haspopup="dialog" onClick=${() => c.projectPart(at)}>
    <${State} of=${p.shown} /><span class="dlg-what">${p.what}</span>
    ${p.agents.length ? html`<span class="dlg-foot"><${Dot} token="success" pulse />${d.agents(p.agents.length)}</span>`
      : p.state === 'open' ? html`<span class="dlg-foot">${p.waits_for.length ? d.waitsFor(p.waits_for.join(', ')) : d.canStart}</span>` : null}
  </button>`
}

/** The parts in columns by what they need, a line for each need. The lines are measured after the tiles stand */
function Flow({ card, open, tile }) {
  const box = useRef(null)
  const [lines, setLines] = useState({})
  const draw = () => {
    const el = box.current
    if (!el?.getBoundingClientRect) return
    const base = el.getBoundingClientRect()
    const spot = Object.fromEntries([...el.querySelectorAll('[data-part]')].map(x => [x.getAttribute('data-part'), x.getBoundingClientRect()]))
    const next = Object.fromEntries(card.edges.filter(([a, z]) => spot[a] && spot[z]).map(([a, z]) => {
      const x1 = spot[a].right - base.left, y1 = spot[a].top + spot[a].height / 2 - base.top
      const x2 = spot[z].left - base.left, y2 = spot[z].top + spot[z].height / 2 - base.top
      return [`${a}>${z}`, `M${x1} ${y1}H${x2 - 40}C${x2 - 18} ${y1} ${x2 - 22} ${y2} ${x2} ${y2}`]
    }))
    setLines(was => (JSON.stringify(was) === JSON.stringify(next) ? was : next))
  }
  useEffect(draw)
  useEffect(() => {
    if (typeof ResizeObserver !== 'function' || !box.current) return undefined
    const eye = new ResizeObserver(draw)
    eye.observe(box.current)
    return () => eye.disconnect()
  }, [card.slug])
  const last = Math.max(...card.parts.map(p => p.column))
  return html`<div class="dlg-flow" role="group" aria-label=${T().delegations.parts(card.title)}><div class="dlg-flow-in" ref=${box}>
    <svg class="dlg-lines" aria-hidden="true" focusable="false">${card.edges.map(([a, z]) => html`<path key=${`${a}>${z}`} data-edge=${`${a}>${z}`}
      class=${open === a || open === z ? 'is-near' : ''} d=${lines[`${a}>${z}`] ?? ''} />`)}</svg>
    ${Array.from({ length: last + 1 }, (_, n) => html`<div class="dlg-col" key=${n}>${card.parts.filter(p => p.column === n).map(tile)}</div>`)}
  </div></div>`
}

function AgentRow({ a, s }) {
  const d = T().delegations
  return html`<li><${Dot} token="success" pulse /><span>${a.description || `${a.type}, ${d.unnamed}`}</span>${a.since_ms
    ? html`<span class="muted small mono">${duration(Math.max(0, (s.now || Date.now()) - a.since_ms))}</span>` : null}</li>`
}

function Agents({ list, more, s }) {
  const d = T().delegations
  return html`<ul class="dlg-now">${list.map(a => html`<${AgentRow} key=${a.id} a=${a} s=${s} />`)}${more > 0 ? html`<li class="muted">${d.moreAgents(more)}</li>` : null}</ul>`
}

function Card({ card, s, c }) {
  const d = T().delegations
  const [slug, part] = String(s.ui.projectPart ?? '').split('/')
  const open = slug === card.slug ? part : null
  const count = st => card.parts.filter(p => p.shown === st).length
  const tile = p => html`<${Tile} key=${p.id} p=${p} at=${`${card.slug}/${p.id}`} open=${open === p.id} c=${c} />`
  const agents = [...card.parts.flatMap(p => p.agents), ...card.agents]
  const meta = [card.problem ? null : d.done(card.done, card.total), card.asks ? d.asksHere(card.asks) : null, count('stuck') ? d.stuckHere(count('stuck')) : null,
    card.stream ? d.stream : null, card.tab?.workspace ? d.workspace(card.tab.workspace) : null].filter(Boolean)
  return html`<section class="panel panel-pad dlg-card" aria-labelledby=${`dlg-${card.slug}`}>
    <div class="dlg-card-head"><div><h3 class="dlg-title" id=${`dlg-${card.slug}`}>${card.title}</h3><p class="muted small">${meta.join(' · ')}</p></div>
      ${card.tab ? html`<${Btn} title=${card.tab.name} u="project-tab" onClick=${() => jumpToTab(s, c, card.tab.ref)}>${T().btnToTab}<//>` : null}</div>
    ${card.problem ? html`<p class="dlg-broken" role="note">${d.broken} <span>${card.problem}</span></p>` : html`
      <div class="dlg-bar" aria-hidden="true">${BAR.flatMap(st => card.parts.filter(p => p.shown === st).map(p => html`<i key=${p.id} class=${`is-${st}`}></i>`))}</div>
      ${s.ui.projectView === 'flow' && card.edges.length ? html`<${Flow} card=${card} open=${open} tile=${tile} />`
        : html`<div class="dlg-tiles" role="group" aria-label=${d.parts(card.title)}>${card.parts.map(tile)}</div>`}`}
    ${card.running ? html`<${Agents} list=${agents} more=${card.more_agents} s=${s} />` : html`<p class="muted small dlg-now">${d.noAgent}</p>`}
  </section>`
}

function Links({ ids, card, none, c }) {
  if (!ids.length) return html`<span class="muted">${none}</span>`
  const by = new Map(card.parts.map(p => [p.id, p]))
  return html`<ul class="dlg-links">${ids.map(id => html`<li key=${id}><button type="button" class="dlg-link" data-u="project-part-link" onClick=${() => c.projectPart(`${card.slug}/${id}`)}>${by.get(id)?.what ?? id}</button>
    ${by.get(id) ? html`<${State} of=${by.get(id).shown} />` : null}</li>`)}</ul>`
}

/** One part beside the page. Escape closes it (app.js), the focus goes back to the tile (overlays.js Drawer) */
function PartPanel({ card, p, s, c }) {
  const d = T().delegations
  const f = d.part
  const row = (name, body) => html`<dt>${name}</dt><dd>${body}</dd>`
  return html`<${Drawer} title=${p.what} id="dlg-part" cls="dlg-panel" onClose=${() => c.projectPart(null)}>
    <p class="dlg-panel-state"><${State} of=${p.shown} />${p.shown !== p.state ? html` <span class="muted small">(${d.state[p.state]})</span>` : null}<span class="muted small mono">${p.id}</span></p>
    <dl class="dlg-facts">
      ${row(f.needs, html`<${Links} ids=${p.needs} card=${card} none=${f.none} c=${c} />`)}
      ${row(f.after, html`<${Links} ids=${p.after} card=${card} none=${f.none} c=${c} />`)}
      ${row(f.pull, p.pr ? html`<a href=${p.url} target="_blank" rel="noopener noreferrer">${p.pr}</a> <span class="muted">${[d.github[p.github] ?? d.github.unknown, p.github === 'open' ? d.ci[p.ci] : null].filter(Boolean).join(', ')}</span>`
        : html`<span class="muted">${f.noPull}</span>`)}
      ${p.repo ? row(f.repo, p.repo) : null}
      ${p.branch ? row(f.branch, html`<code>${p.branch}</code>`) : null}
      ${p.result ? row(f.result, p.result) : null}
      ${row(f.checked, p.checked ? p.checked : html`<span class="muted">${f.notChecked}</span>`)}
      ${row(f.agents, p.agents.length ? html`<${Agents} list=${p.agents} more=${0} s=${s} />` : html`<span class="muted">${d.noAgent}</span>`)}
    </dl>
    ${card.tab ? html`<${Btn} title=${card.tab.name} u="project-part-tab" onClick=${() => jumpToTab(s, c, card.tab.ref)}>${T().btnToTab}<//>` : null}
  <//>`
}

function Loose({ list, s, c }) {
  const d = T().delegations
  if (!list.length) return null
  return html`<section class="panel panel-pad dlg-loose" aria-labelledby="dlg-loose-head"><h3 class="dlg-title" id="dlg-loose-head">${d.loose}</h3><p class="muted small">${d.looseSub}</p>
    ${list.map(x => html`<div class="dlg-loose-row" key=${x.id}><div class="dlg-card-head"><div><strong>${x.tab?.name ?? x.name}</strong>
      <p class="muted small">${[x.tab?.workspace ? d.workspace(x.tab.workspace) : x.project, d.agents(x.running)].join(' · ')}</p></div>
      ${x.tab ? html`<${Btn} title=${x.tab.name} u="project-loose-tab" onClick=${() => jumpToTab(s, c, x.tab.ref)}>${T().btnToTab}<//>` : null}</div>
      <${Agents} list=${x.agents} more=${x.more_agents} s=${s} /></div>`)}</section>`
}

export function DelegationsPage({ s, c }) {
  const t = T()
  const d = t.delegations
  const { data, status, error } = s.projects ?? {}
  // read on opening, when the server says something changed (rev), and after a restart
  useEffect(() => { c.loadDelegations() }, [s.delegations?.rev, s.server?.started_ms])
  if (!data) {
    return html`<div class="col col-page dlg"><section class="panel panel-pad" role="status">${status === 'error' ? html`<p>${d.failed} ${error}</p>
      <${Btn} u="project-retry" onClick=${() => c.loadDelegations()}>${t.retry}<//>` : html`<p class="muted"><${Spinner} /> ${d.loading}</p>`}</section></div>`
  }
  const [slug, id] = String(s.ui.projectPart ?? '').split('/')
  const card = data.cards.find(x => x.slug === slug)
  const part = card?.parts.find(p => p.id === id)
  const notes = [data.sources.inbox ? null : d.noInbox, data.sources.sessions ? null : d.noSessions, data.sources.asking ? d.asking : null].filter(Boolean)
  return html`<div class="col col-page dlg">
    <div class="dlg-top"><div><h2 class="dlg-h">${d.tab}</h2>
      <p class="muted">${[d.head.projects(data.cards.length), d.head.agents(data.running), d.head.waits(data.questions.length)].join(', ')}</p></div>
      <${Segmented} label=${d.view.label} values=${[['tiles', d.view.tiles], ['flow', d.view.flow]]} current=${s.ui.projectView === 'flow' ? 'flow' : 'tiles'} onPick=${v => c.projectView(v)} u="project-view" /></div>
    ${status === 'error' ? html`<p class="dlg-broken" role="status">${d.failed} ${error}</p>` : null}
    <${Asks} list=${data.questions} s=${s} c=${c} />
    <${Odd} cards=${data.cards} />
    ${data.cards.length ? data.cards.map(x => html`<${Card} key=${x.slug} card=${x} s=${s} c=${c} />`) : html`<${Empty}>${d.empty}<//>`}
    <${Loose} list=${data.loose} s=${s} c=${c} />
    ${notes.length ? html`<p class="muted small dlg-notes" role="status">${notes.join(' ')}</p>` : null}
    ${part ? html`<${PartPanel} card=${card} p=${part} s=${s} c=${c} />` : null}
  </div>`
}

/** The page's steps for the controller (app.js) */
export function delegationsActions({ get, set, setUi, save, read, act, problem }) {
  let asked = 0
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
    /** `how`: yes approves, no closes it as not wanted with the reason, words close it with the answer as its note.
     *  True once it went through. `was`: the item as this page saw it, so an answer given elsewhere is not overrun */
    async projectAnswer(key, how, words) {
      const text = String(words ?? '').replace(/\s+/g, ' ').trim()
      if (how === 'words' && !text) return false
      const no = T().delegations.noNote
      const res = how === 'yes' ? await act('do_it', { keys: [key], yes: true, was: 'open' })
        : await act('settle', { keys: [key], outcome: how === 'no' ? 'not_doing' : 'done', text: how === 'no' ? (text ? `${no}: ${text}` : no) : text, was: 'open' })
      acts.loadDelegations({ fresh: true })
      return !!res?.ok
    },
  }
  return acts
}
