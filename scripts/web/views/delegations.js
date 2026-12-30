// SPDX-License-Identifier: MIT
// The cockpit, the page "Projects". On top what waits for the person across all projects, one line each with the way to
// the inbox, then one question at a time to answer here (it stays until the person moves on), then what contradicts itself. Below in three bands: now (projects as cards, and work the server
// recognised without a project), resting and finished (a row each, closed with one click, taken back in its place).
// The server put it together (delegations.py, GET /api/delegations), the band included; nothing is worked out here but
// where the lines of the flow run. An answer goes through the verbs every inbox item has.
// Styles: delegations.css under .dlg.

import { html, useEffect, useLayoutEffect, useRef, useState } from '../vendor/htm-preact-3.1.1.module.js'
import { T } from '../text.js'
import { areaKey, canTab, personOf, roundId } from '../logic.js'
import { Agents, Bands, Beyond, Dots, GoWords, Headline, Said, State, TWICE_MS, bold, goSaw, heldWord, isolated, useSteps } from './delegations-bands.js'
import { Segmented } from './detail.js'
import { jumpToTab } from './home.js'
import { Drawer } from './overlays.js'
import { Btn, Spinner } from './parts.js'

export { lanes, staysOpen } from './delegations-bands.js'

/** Nobody is there who would hear of an answer: a click starts the coordinator again, never anything else does. Where the
 *  task says itself what comes next it asks once, with the words that stand there; other words by then ask anew */
function Starter({ card, c }) {
  const d = T().delegations
  const [busy, setBusy] = useState(false)
  const [sure, setSure] = useState(null)        // what the open question is about (goSaw)
  const [why, setWhy] = useState(null)
  const last = useRef(0)                        // a second click before the button was drawn again
  const saw = goSaw(card)
  const start = async ask => {
    if (busy || Date.now() - last.current < TWICE_MS) return
    last.current = Date.now()
    if (ask && card.next_said) { setSure(saw); return }
    setSure(null)
    setBusy(true)
    setWhy(null)
    const res = await c.projectCoordinator(card.slug, card.next_said ?? '')
    setWhy(res?.why ?? null)
    setBusy(false)
  }
  return html`<p class="dlg-start muted small">${d.noCoordinator} <${Btn} size="sm" busy=${busy} u="project-coordinator" onClick=${() => start(true)}>${d.startCoordinator}<//></p>
    ${why ? html`<p class="dlg-broken" role="status">${why}</p>` : null}${sure === saw ? html`<div class="dlg-sure" role="alert"><${GoWords} card=${card} /><div class="btn-row"><${Btn} variant="primary" u="project-go-sure" onClick=${() => start(false)}>${d.go.start}<//>
      <${Btn} variant="ghost" u="project-close-not" onClick=${() => setSure(null)}>${d.cancel}<//></div></div>` : null}`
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
  const alone = q.mine ? cards.find(x => x.key === q.card && x.start) : null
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
    <div class="dlg-label"><h3 class="dlg-label-word" id="dlg-ask-head">${d.answerHere}</h3>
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
    ${alone && !gone ? html`<${Starter} key=${alone.key} card=${alone} c=${c} />` : null}
  </section>`
}

/** Everything that waits for the person across all projects, one line each: the question, where it comes from, and the
 *  way to answer it in the inbox view */
function Waiting({ list, cards, c }) {
  const d = T().delegations
  if (!list.length) return null
  const whatOf = q => cards.find(x => x.key === q.card)?.parts.find(p => p.id === q.part)?.what
  return html`<section class="panel panel-pad dlg-wait" aria-labelledby="dlg-wait-head"><h3 class="dlg-label-word" id="dlg-wait-head">${d.asks} (${list.length})</h3>
    <ul>${list.map(q => html`<li key=${q.key} data-wait=${q.key}><span class="dlg-wait-q" title=${q.summary}>${isolated(q.summary)}</span>
      <span class="dlg-wait-of muted"><${Dots} list=${[isolated(q.title), whatOf(q) ? isolated(whatOf(q)) : null]} /></span>
      <button type="button" class="dlg-link" data-u="project-wait-open" onClick=${() => c.openItem(q.key)}>${d.answerInInbox}</button></li>`)}</ul></section>`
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
      ${row(f.pull, p.pr ? html`<a href=${p.url} target="_blank" rel="noopener noreferrer">${p.pr}</a> <span class="muted">${[d.github[p.github] ?? d.github.unknown, p.github === 'open' && p.conflict ? d.conflict : null, p.github === 'open' ? d.ci[p.ci === 'passed' && p.required_unknown ? 'passed_unsure' : p.ci] : null,
        p.github === 'open' && p.behind ? d.behind(p.behind) : null].filter(Boolean).join(', ')}</span>`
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
      ${own ? html`<p class="muted">${draft.ended ? f.endedSub : f.sessionSub}</p>` : null}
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
    if (!at || at === document.body || at.getAttribute?.('data-head') === 'page' || ['project-new', 'project-from-session'].includes(at.getAttribute?.('data-u'))) document.getElementById?.(`dlg-tasks-${made}`)?.focus?.()
    c.projectSeen()
  }, [made, s.ui.projectForm, data])
  const card = data.cards.find(x => String(s.ui.projectPart ?? '').startsWith(`${x.key}/`))
  const launches = canTab(s, 'launch')
  const part = card?.parts.find(p => `${card.key}/${p.id}` === s.ui.projectPart)
  const notes = [data.sources.inbox ? null : d.noInbox, data.sources.sessions || !data.cards.some(x => x.band === 'now') ? null : d.noSessions, data.sources.reading ? d.reading : null, data.sources.unread ? d.unread(data.sources.unread) : null, data.sources.asking ? d.asking : null].filter(Boolean)
  return html`<div class="col col-page dlg" ref=${root}>
    <div class="dlg-top"><div><h2 class="dlg-h" tabindex="-1" data-head="page">${d.tab}</h2>
      <${Headline} data=${data} h=${h} c=${c} /></div>
      <div class="dlg-top-acts">${personOf(s) ? null : html`<${Btn} variant="primary" disabled=${!launches} u="project-new" onClick=${() => c.projectForm('new')}>${d.form.open}<//>`}
      <${Segmented} label=${d.view.label} values=${[['tiles', d.view.tiles], ['flow', d.view.flow]]} current=${s.ui.projectView === 'flow' ? 'flow' : 'tiles'} onPick=${v => c.projectView(v)} u="project-view" /></div></div>
    ${launches || personOf(s) ? null : html`<p class="muted small dlg-nolaunch">${d.form.noLaunch}</p>`}
    ${status === 'error' ? html`<p class="dlg-broken" role="status">${d.failed} ${error}</p>` : null}
    <${Waiting} list=${data.questions} cards=${data.cards} c=${c} />
    <${Asks} list=${data.questions} answers=${data.answers ?? []} cards=${data.cards} known=${data.sources.inbox} c=${c} />
    <${Odd} cards=${data.cards} />
    <${Bands} data=${data} s=${s} c=${c} h=${h} />
    ${notes.length ? html`<p class="muted small dlg-notes" role="status">${notes.join(' ')}</p>` : null}
    <${Beyond} x=${data.beyond} s=${s} c=${c} />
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
    /** Whether the finished projects are shown under their toggle; kept like the view */
    projectFinished(open) {
      save('bridge-cockpit.projectFinished', open ? 'open' : 'closed')
      setUi({ projectFinished: !!open })
    },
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
    projectForm(of, { name = '', area = '', goal = '', ended = false, drop = null } = {}) {
      if (drop) patch(drop, null)
      if (of && !get().ui.projectDrafts?.[of]) {
        const { boot, ui } = get()
        const place = (boot?.config?.areas ?? []).find(a => areaKey(a) === areaKey(area)) ?? (boot?.config?.areas ?? []).find(a => ui.area && areaKey(a) === areaKey(ui.area))
        patch(of, { id: roundId(), goal: String(goal ?? ''), ended, released: '', name: String(name ?? '').replace(/\s+/g, ' ').trim().slice(0, 80), area: place ?? '', sending: false, why: null })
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
    /** The coordinator of a task again (actions_work.py v_coordinator_start); `saw`: its note on what comes next as shown.
     *  `anyway`: "Start anyway" confirmed beside the sessions that may be its coordinator (their mark).
     *  {ok, why}: a refusal, to be said in its place; why a start failed stands on the card */
    async projectCoordinator(slug, saw, anyway) {
      const res = await act('coordinator_start', anyway ? { slug, saw, anyway } : { slug, saw }, { own: true })
      await acts.loadDelegations({ fresh: true })
      const code = res?.error?.code
      return { ok: !!res?.ok, why: code === 'point_moved' ? T().delegations.go.moved : code ? problem(res.error) : null }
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
      return came(res, () => ![...(get().projects?.data?.seen ?? []), ...(get().projects?.data?.ended ?? [])].some(x => x.id === id), T().delegations.found)
    },
    /** "Not here": this session does not work on this project (actions_chats.py v_session_unlink). {undo, why} */
    async projectNotHere(sid, slug) {
      const res = await act('session_unlink', { session: sid, slug }, { own: true })
      const got = await came(res, () => false, { moved: null, failed: T().delegations.notHere.failed })
      return { undo: got.undo ?? [], why: got.ok ? null : got.why }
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
