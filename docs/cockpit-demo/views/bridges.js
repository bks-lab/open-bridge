// SPDX-License-Identifier: MIT
// The cockpit, the Bridges page: who can be asked, one question to several of them, and what came back.
// It draws GET /api/rounds (rounds.py): the directory and the rounds of skills/a2a/scripts/a2a_round.py
// (skills/a2a/references/rounds.md).
//
// What holds here: nothing goes out but by the button in RoundDialog, which shows every recipient with way and
// environment and the whole text, and sends over exactly the ways it shows (conf.parts). A state says what was seen and
// when, also of a look that failed, never "online". What the other side wrote is a
// quote: text without links or buttons (Prose plain), handed to nobody. Sessions of this machine are only shown.
// The rules every component keeps stand at the head of components.js; the styles live in bridges.css under .brg.

import { html, useEffect, useState } from '../vendor/htm-preact-3.1.1.module.js'
import {
  ROUND_MAX, ROUND_TEXT_MAX, a2aTrouble, chatStamp, roundAfter, roundAnew, roundDraftOf, roundEdit, roundHeld, roundId, roundLost, roundOver, roundPartNew, roundPartOpen, roundParts, roundRoute,
} from '../logic.js'
import { T, language } from '../text.js'
import { Segmented } from './detail.js'
import { FolderBar } from './header.js'
import { A2A_TRAFFIC_PAGE, BRIDGES_PAGE, a2aTrafficOn } from './nav.js'
import { Btn, Icon, Spinner, StateLine } from './parts.js'
import { Prose } from './prose.js'
import { sessionState } from './sessions.js'

const TONE = { answered: 'success', needs_you: 'warning', unclear: 'warning', failed: 'danger', sent: 'secondary', in_progress: 'secondary' }
const SESSIONS_SHOWN = 6
const LONG = 900            // an answer beyond this is folded
const FRESH_MS = 15 * 60000 // a look older than this says nothing about now
const SEARCH_FROM = 11      // rows; fewer are seen at a glance
const DOT = { ok: 'success', old: 'on-surface-muted', failed: 'danger', unknown: 'on-surface-muted' }
const RANK = { ok: 0, old: 0, unknown: 1, failed: 2 }
const FOCUS_AT = { going: '.brg-going', why: '.brg-why', ask: '.brg-ask textarea' }
const isTest = e => e.environment === 'test' || e.environment === 'dev'
const routeKeyOf = e => e.routes?.[0]?.key
const agoOf = (iso, now, b) => b.dur(now - Date.parse(iso))

// ---------------------------------------------------------------- who is there

/** What was seen over one way, and when; for a peer behind a broker the card proves only that the broker answered */
function seenWord(st, via, now, b) {
  const ago = st?.at && agoOf(st.at, now, b)
  if (st?.kind === 'card' && ago) return via ? b.seen.broker(via, ago) : b.seen.card(ago)
  if (st?.kind !== 'unreachable') return b.seen.unknown
  const failed = st.checked_at ? b.seen.failed(via, agoOf(st.checked_at, now, b)) : b.seen.never
  // behind a broker `at` is when the broker answered, never when the peer was there
  return ago ? `${failed} · ${via ? b.seen.brokerLast(via, ago) : b.seen.last(ago)}` : failed
}

/** The same for the dot: ok (answered lately), old (a success from long ago), failed, unknown */
function seenKind(st, now) {
  if (st?.kind === 'unreachable') return 'failed'
  if (st?.kind !== 'card' || !st.at) return 'unknown'
  return now - Date.parse(st.at) <= FRESH_MS ? 'ok' : 'old'
}

const canAsk = e => !!e.can_ask && !!routeKeyOf(e)
const isBare = e => e.state?.kind === 'no_address'
const rankOf = (e, now) => (canAsk(e) ? RANK[seenKind(e.state, now)] : 3)
const rowMatches = (e, q) => [e.name, e.id, e.owner, e.summary, ...(e.routes ?? []).map(r => r.key)].some(x => x?.toLowerCase().includes(q))

const EnvMark = ({ e, b }) => (isTest(e) ? html`<span class="brg-env">${b.env[e.environment]}</span>` : null)

/** What the button of a row opens: the whole summary, the owner and every way with what was seen over it */
function Details({ e, id, now, t }) {
  const b = t.bridges
  const way = roundRoute(e)
  return html`<div class="brg-details small" id=${id}>${e.summary ? html`<p>${e.summary}</p>` : null}
    ${e.owner ? html`<p class="muted">${b.owner(e.owner)}</p>` : null}
    ${e.state?.error && !way ? html`<p class="brg-raw">${e.state.error}</p>` : null}
    ${way ? html`<ul class="brg-ways">${e.routes.map(r => { const st = r.state ?? (r === way ? e.state : null)
      const why = t.agentTrouble[a2aTrouble(st?.error)]?.title
      return html`<li key=${r.key}><span class="brg-name"><code>${r.key}</code><span class="muted">${r.via ? b.way.via(r.via) : b.way.direct}</span>
          ${r === way && e.routes.length > 1 ? html`<strong>${b.taken}</strong>` : null}</span>
        <span class="muted">${seenWord(st, r.via, now, b)}${why ? ` · ${why}` : ''}</span>
        ${st?.error ? html`<span class="brg-raw">${st.error}</span>` : null}</li>` })}</ul>` : null}</div>`
}

function Row({ e, on, off, box, onFlip, now, t }) {
  const b = t.bridges
  const [open, setOpen] = useState(false)
  const way = roundRoute(e)
  const ask = canAsk(e)
  const kind = seenKind(e.state, now)
  const id = `brg-more-${e.key}`
  const words = html`<span class="brg-who">
    <span class="brg-name"><strong>${e.name || e.id}</strong><${EnvMark} e=${e} b=${b} /></span>
    ${e.summary ? html`<span class="brg-sum small" title=${e.summary}>${e.summary}</span>` : null}
    ${isBare(e) ? null : html`<span class="brg-state-line small"><span class=${`dot brg-dot is-${kind} tk-${DOT[kind]}`} aria-hidden="true"></span>
      <span class="brg-seen muted">${ask ? seenWord(e.state, way.via, now, b) : b.seen.noRoute}</span></span>`}</span>`
  return html`<li class=${`brg-row${ask ? '' : ' is-off'}${on ? ' is-on' : ''}`}><div class="brg-line">
      ${ask && box ? html`<label><input type="checkbox" value=${routeKeyOf(e)} checked=${on} disabled=${off} onChange=${onFlip} />${words}</label>` : words}
      <button type="button" class="btn btn-ghost btn-xs brg-more" aria-expanded=${open ? 'true' : 'false'} aria-controls=${open ? id : undefined}
        aria-label=${b.details(e.name || e.id)} title=${b.details(e.name || e.id)} onClick=${() => setOpen(!open)}><${Icon} name=${open ? 'chevronDown' : 'chevronRight'} /></button></div>
    ${open ? html`<${Details} e=${e} id=${id} now=${now} t=${t} />` : null}</li>`
}

/** The agent sessions of this machine: name and state, no box, no button. A round has no key for them */
function Here({ s, t }) {
  const b = t.bridges
  const list = s.sessions?.sessions ?? []
  if (!list.length) return null
  return html`<section class="panel brg-here" aria-labelledby="brg-here">
    <h3 class="sec-title" id="brg-here">${b.here}</h3><p class="muted small">${b.hereNote}</p>
    <ul class="brg-list">${list.slice(0, SESSIONS_SHOWN).map(x => { const [st, token] = sessionState(x)
      return html`<li class="brg-row" key=${x.id}><span class="brg-ses">${x.name}</span><${StateLine} token=${token} word=${t.sessionStatus[st] ?? st} /></li>` })}</ul>
    ${list.length > SESSIONS_SHOWN ? html`<p class="muted small">${b.hereMore(list.length - SESSIONS_SHOWN)}</p>` : null}</section>`
}

/** One group: who answers first, and a button for all of those. It never takes a test system, nor more than fit */
function Group({ g, rows, hits, picked, pick, held, one, now, t }) {
  const b = t.bridges
  const all = hits.filter(e => canAsk(e) && !isTest(e) && seenKind(e.state, now) === 'ok').map(routeKeyOf)
  const more = all.filter(k => !picked.includes(k)).slice(0, ROUND_MAX - picked.length)
  const label = more.length ? b.pickAll(all.length) : b.unpickAll
  return html`<div class="brg-of"><div class="brg-head"><h4 class="brg-group" id=${`brg-${g}`}>${b.group[g]}</h4>
      ${all.length > 1 && (more.length || all.some(k => picked.includes(k))) ? html`<${Btn} size="xs" variant="ghost" disabled=${held} label=${`${b.group[g]}: ${label}`}
        onClick=${() => pick(more.length ? [...picked, ...more] : picked.filter(k => !all.includes(k)))}>${label}<//>` : null}</div>
    <ul class="brg-list" aria-labelledby=${`brg-${g}`}>${rows.map(e => { const key = routeKeyOf(e)
      const on = picked.includes(key)
      return html`<${Row} key=${e.key} e=${e} box=${e !== one?.entry} on=${on} off=${held || (picked.length >= ROUND_MAX && !on)}
        onFlip=${() => pick(on ? picked.filter(k => k !== key) : [...picked, key])} now=${now} t=${t} />` })}</ul></div>`
}

function Directory({ s, c, dir, one, now, t }) {
  const b = t.bridges
  const entries = dir?.entries ?? []
  // what the draft names and the directory lists: exactly this is counted, ticked and asked
  const picked = roundParts(dir, s.roundDraft.to).map(p => p.to)
  const held = roundHeld(s.roundDraft)
  const pick = to => c.roundDraft({ to })
  const isOn = e => canAsk(e) && picked.includes(routeKeyOf(e))
  const tests = entries.filter(isTest)
  // chosen ones stay in sight, before a search too: what a question goes to never stands hidden
  const seen = entries.filter(e => !isTest(e) || s.ui.roundTests || isOn(e))
  const long = seen.filter(e => !isBare(e)).length >= SEARCH_FROM
  const q = long ? (s.ui.roundFind ?? '').trim().toLowerCase() : ''
  const hits = seen.filter(e => !q || rowMatches(e, q))
  const shown = seen.filter(e => hits.includes(e) || isOn(e)).sort((x, y) => rankOf(x, now) - rankOf(y, now))
  const bare = shown.filter(isBare)
  const rest = shown.filter(e => !isBare(e))
  const old = (dir?.sources ?? []).filter(x => !x.ok)
  return html`<section class="panel brg-dir" aria-labelledby="brg-dir">
    <div class="brg-head"><h3 class="sec-title" id="brg-dir">${b.directory}</h3>
      <${Btn} size="xs" variant="ghost" icon="reload" u="rounds-look" title=${b.lookTitle} busy=${!!s.bridges?.data?.asking} onClick=${() => c.loadRounds({ fresh: true })}>${s.bridges?.data?.asking ? b.looking : b.look}<//></div>
    ${long ? html`<input class="input input-sm brg-find" type="search" aria-label=${b.find} placeholder=${b.find} value=${s.ui.roundFind ?? ''} onInput=${e => c.roundFind(e.currentTarget.value)} />` : null}
    <div class="brg-picks"><span class="brg-picked small" role="status">${picked.length && !one ? b.picked(picked.length) : ''}</span>
      ${picked.length && !one ? html`<${Btn} size="xs" variant="ghost" disabled=${held} onClick=${() => pick([])}>${b.unpick}<//>` : null}</div>
    ${['own', 'others'].map(g => { const of = list => list.filter(e => (e.group === 'own' ? 'own' : 'others') === g)
      return of(rest).length ? html`<${Group} key=${g} g=${g} rows=${of(rest)} hits=${of(hits)} picked=${picked} pick=${pick} held=${held} one=${one} now=${now} t=${t} />` : null })}
    ${q && !shown.length ? html`<p class="muted small">${b.noMatch}</p>` : null}
    ${picked.length >= ROUND_MAX ? html`<p class="small" role="note">${b.most(ROUND_MAX)}</p>` : null}
    ${tests.length ? html`<${Btn} size="xs" variant="ghost" pressed=${!!s.ui.roundTests} onClick=${() => c.roundTests(!s.ui.roundTests)}>${s.ui.roundTests ? b.hideTest : b.showTest(tests.length)}<//>` : null}
    ${bare.length ? html`<details class="brg-bare" open=${rest.length ? undefined : true}><summary class="small muted">${b.bare(bare.length)}</summary>
      <p class="muted small">${b.bareHow} <code>${'a2a: [<way>/<id>]'}</code> ${b.bareIn} <code>infra/instances/</code>${b.bareWay}</p>
      <ul class="brg-list">${bare.map(e => html`<${Row} key=${e.key} e=${e} now=${now} t=${t} />`)}</ul></details>` : null}
    ${old.map(x => html`<p class="brg-warn small" key=${x.name} title=${x.error || undefined}>${x.at ? b.sourceOld(x.name, now - Date.parse(x.at)) : b.sourceNone(x.name)}</p>`)}
    ${(dir?.warnings ?? []).map((w, i) => html`<p class="brg-warn small" key=${i} title=${w}>${b.warning(w)}</p>`)}</section>`
}

function NobodyYet({ b }) {
  return html`<section class="panel panel-pad brg-empty"><h3 class="sec-title">${b.empty.title}</h3>
    <ul><li>${b.empty.peer} <code>infra/a2a-peers/</code></li><li>${b.empty.broker} <code>infra/a2a-brokers/</code></li></ul>
    <p>${b.empty.docs} <code>docs/a2a-brokers.md</code></p></section>`
}

// ---------------------------------------------------------------- the question

/** Why the last press sent nothing, or that nobody can tell. Then looking comes first and only reads; the way on, the
 *  same question through the dialog, stands there once nothing was found, and a new question only after a warning */
function Why({ why, c, b, s, to }) {
  const [armed, arm] = useState(false)
  const own = why.maybe_out ? b.why[why.code] : b.refused[why.code] ?? b.refused.other
  return html`<div class=${`brg-why${why.maybe_out ? ' is-maybe' : ''}`} role="alert" tabindex="-1">
    <strong>${why.maybe_out ? b.maybeOut : b.notSent}</strong><p>${own}</p>
    ${why.message && (why.maybe_out || !b.refused[why.code]) ? html`<p class="muted small">${why.message}</p>` : null}
    ${why.looked ? html`<p><strong>${b.notThere}</strong></p>` : null}
    ${armed ? html`<p>${b.anewWarn}</p>` : null}
    ${why.maybe_out ? html`<div class="btn-row"><${Btn} size="sm" title=${b.lookForTitle} onClick=${() => c.roundLook()}>${b.lookFor}<//>
      ${why.looked ? html`<${Btn} size="sm" u="round-review" onClick=${() => c.roundReview(to)}>${b.sendAfter}<//>` : null}
      ${a2aTrafficOn(s) ? html`<${Btn} size="sm" variant="ghost" onClick=${() => c.setPage(A2A_TRAFFIC_PAGE)}>${T().a2a.tab}<//>` : null}
      <${Btn} size="sm" variant=${armed ? 'danger' : 'ghost'} onClick=${() => (armed ? c.roundAnew() : arm(true))}>${armed ? b.anewSure : b.looked}<//></div>` : null}</div>`
}

function Composer({ s, c, parts, one, ready, t }) {
  const b = t.bridges
  const draft = s.roundDraft
  const held = roundHeld(draft)
  const n = parts.length
  const left = ROUND_TEXT_MAX - draft.text.length
  const go = n === 1 ? b.askOne(parts[0].name) : b.review(n)
  return html`<section class=${`panel brg-ask${draft.why ? ' is-tall' : ''}`} aria-labelledby="brg-ask">
    <h3 class="sec-title" id="brg-ask">${one ? b.askThis(one.part.name) : b.askRound}</h3>
    <textarea class="input textarea" rows="3" maxlength=${ROUND_TEXT_MAX} aria-label=${b.question} placeholder=${b.placeholder}
      value=${draft.text} disabled=${held} onInput=${e => c.roundDraft({ text: e.currentTarget.value })}></textarea>
    ${draft.why ? html`<${Why} why=${draft.why} c=${c} b=${b} s=${s} to=${draft.to} />` : null}
    ${draft.sent ? html`<p class="brg-going" tabindex="-1"><${Spinner} /> ${b.going}</p>` : null}
    ${held ? null : html`<div class="brg-go">
      <span class="muted small">${n ? b.chosen(parts.map(p => p.name).join(', ')) : b.choose}${left < 500 ? ` · ${b.left(left)}` : ''}</span>
      <${Btn} variant="primary" u="round-review" disabled=${!n || !draft.text.trim() || !ready} onClick=${() => c.roundReview(parts.map(p => p.to))}>${go}<//></div>`}</section>`
}

/** The one place a question goes out from (ui.confirm kind round): what stands here, down to the way, is what is sent */
export function RoundDialog({ conf, c, now, dialogRef }) {
  const b = T().bridges
  const n = conf.parts.length
  return html`<div class="overlay overlay-center">
    <div class="dialog dialog-wide brg-dialog" role="dialog" aria-modal="true" aria-labelledby="round-title" ref=${dialogRef}>
      <h2 class="sec-title" id="round-title">${b.dialog.title(n)}</h2>
      <h3 class="label-caps">${b.dialog.to}</h3>
      <ul class="brg-to">${conf.parts.map(p => html`<li key=${p.key}><strong>${p.name}</strong> <span>${p.via ? b.way.via(p.via) : b.way.direct}</span> <code class="small">${p.key}</code>
        <span class=${isTest(p) ? 'brg-env' : 'muted'}>${b.env[p.environment] ?? b.env.none}</span>
        ${p.state ? html` <span class=${`small ${p.state.kind === 'card' ? 'muted' : 'brg-doubt'}`}>${seenWord(p.state, p.via, now, b)}</span>` : null}
        ${p.instead ? html` <span class="brg-instead small">${b.dialog.instead(p.instead.via)}</span>` : null}</li>`)}</ul>
      <h3 class="label-caps">${b.dialog.text}</h3>
      <div class="brg-text" tabindex="0">${conf.text}</div>
      ${conf.again ? html`<p>${b.dialog.again}</p>` : null}
      <p class="muted small">${b.dialog.note}</p>
      <div class="btn-row dialog-acts">
        <button type="button" class="btn btn-secondary btn-sm" data-autofocus onClick=${() => c.cancelConfirm()}><span class="btn-label">${b.back}</span></button>
        <${Btn} variant="primary" u="round-send" onClick=${() => c.roundSend()}>${b.send(n)}<//>
      </div>
    </div></div>`
}

// ---------------------------------------------------------------- what came back

function Answer({ text, cut, b }) {
  const long = text.length > LONG
  const [all, setAll] = useState(false)
  return html`<div class="brg-back"><p class="muted small">${b.untrusted}</p>
    <div class=${`brg-answer${long && !all ? ' is-cut' : ''}`}><${Prose} text=${text} plain /></div>
    ${long && !all ? html`<${Btn} size="xs" variant="ghost" onClick=${() => setAll(true)}>${b.showAll}<//>` : null}
    ${cut ? html`<p class="muted small">${b.cut}</p>` : null}</div>`
}

/** What is known beyond the state: a reason, and whether anything more will come */
function hintsOf(p, closed, b) {
  const lost = p.error?.class === 'no_task_id'
  const out = []
  if (p.status === 'failed') out.push(p.error ? b.error[p.error.class] ?? b.error.other : b.theyFailed)
  if (p.status === 'unclear') out.push(b.unclearHint)
  if (p.status === 'needs_you') out.push(b.needsHint)
  if (lost) out.push(b.noTaskId)
  else if (roundPartOpen(p) && p.error) out.push(b.error.poll)
  if (p.status === 'stopped') out.push(b.stoppedHint)
  if (closed && roundPartOpen(p)) out.push(b.closedHint)
  else if (!lost && roundPartOpen(p) && p.next_poll_at) out.push(b.stillReading)
  return out
}

function Part({ p, closed, now, b }) {
  const at = p.ended_at ?? p.in_progress_at ?? p.sent_at
  const raw = p.error?.class !== 'no_task_id' && p.error?.text
  return html`<li class="brg-part"><div class="brg-part-head"><strong>${p.name || p.key}</strong>
      ${p.via ? html`<span class="muted small">${b.way.via(p.via)}</span>` : null}<${EnvMark} e=${p} b=${b} />
      <span class="brg-state"><${StateLine} token=${TONE[p.status] ?? 'on-surface-muted'} word=${b.status[p.status] ?? p.status} />
      ${at ? html`<time class="muted small mono" datetime=${at}>${chatStamp(Date.parse(at), now, language())}</time>` : null}
      ${roundPartNew(p) ? html`<span class="brg-new">${b.isNew}</span>` : null}</span></div>
    ${hintsOf(p, closed, b).map((x, i) => html`<p class="small" key=${i}>${x}</p>`)}
    ${raw ? html`<p class="brg-raw small">${raw}</p>` : null}
    ${p.note?.text ? html`<p class="brg-note small">${b.theySay}: ${b.quote(p.note.text)}</p>` : null}
    ${p.answer?.text ? html`<${Answer} text=${p.answer.text} cut=${p.answer.truncated} b=${b} />` : null}</li>`
}

function CloseBtn({ r, c, b }) {
  const [armed, arm] = useState(false)
  const waits = r.recipients.some(roundPartOpen)
  return html`<${Btn} size="xs" variant=${armed ? 'danger' : 'ghost'} onClick=${() => (waits && !armed ? arm(true) : c.roundClose([r.id]))}>${armed ? b.closeSure : b.close}<//>`
}

function Round({ r, open, c, now, polling, b }) {
  const parts = r.recipients ?? []
  const fresh = parts.filter(roundPartNew).length
  const answered = parts.filter(p => p.status === 'answered').length
  const one = parts.length === 1
  return html`<li class=${`brg-round${open ? ' is-open' : ''}${fresh ? ' is-new' : ''}`}>
    <button type="button" class="brg-round-head" data-round=${r.id} aria-expanded=${open ? 'true' : 'false'} onClick=${() => c.roundOpen(open ? null : r.id)}>
      <span class="brg-q">${r.text}</span>
      <span class="brg-meta small"><span>${one ? `${parts[0].name}: ${b.status[parts[0].status] ?? parts[0].status}` : b.answered(answered, parts.length)}</span>
        <span class="muted">${b.asked(chatStamp(Date.parse(r.created_at), now, language()))}</span>
        ${r.closed_at ? html`<span class="muted">${b.closed}</span>` : null}${fresh ? html`<span class="brg-new">${b.unread(fresh)}</span>` : null}</span></button>
    ${open ? html`<div class="brg-body">${r.text.length > 160 || r.text.includes('\n') ? html`<div class="brg-text">${r.text}</div>` : null}
      <ul class="brg-parts">${parts.map(p => html`<${Part} key=${p.key} p=${p} closed=${!!r.closed_at} now=${now} b=${b} />`)}</ul>
      <div class="btn-row">${fresh ? html`<${Btn} size="xs" onClick=${() => c.roundRead(r.id)}>${b.markRead}<//>` : null}
        ${!r.closed_at && parts.some(p => (roundPartOpen(p) || p.status === 'stopped') && p.error?.class !== 'no_task_id')
          ? html`<${Btn} size="xs" variant="ghost" busy=${polling} onClick=${() => c.roundPoll(r.id)}>${polling ? b.checking : b.check}<//>` : null}
        ${r.closed_at ? null : html`<${CloseBtn} r=${r} c=${c} b=${b} />`}</div></div>` : null}</li>`
}

function Rounds({ s, c, data, now, b }) {
  const list = data.rounds ?? []
  const live = list.filter(r => !roundOver(r))
  const over = list.filter(roundOver)
  const draw = r => html`<${Round} key=${r.id} r=${r} open=${s.ui.roundOpen === r.id} c=${c} now=${now} polling=${!!data.polling} b=${b} />`
  // the one a link opened stands in sight, also when it is long finished
  const linked = !s.ui.roundsEarlier && over.find(r => r.id === s.ui.roundOpen)
  const closable = over.filter(r => !r.closed_at).slice(0, 50)
  const total = over.length + (data.more ?? 0)
  return html`<section class="panel brg-rounds" aria-labelledby="brg-rounds">
    <div class="brg-head"><h3 class="sec-title" id="brg-rounds">${b.rounds}</h3>
      ${live.some(r => r.recipients.some(roundPartOpen)) ? html`<${Btn} size="xs" variant="ghost" icon="reload" busy=${!!data.polling} onClick=${() => c.roundPoll()}>${data.polling ? b.checking : b.check}<//>` : null}</div>
    ${!list.length ? html`<p class="muted">${b.noRounds}</p>` : null}
    ${data.unreadable?.length ? html`<p class="brg-warn small">${b.unreadable(data.unreadable.length)}</p>` : null}
    ${data.left_out ? html`<p class="brg-warn small">${b.leftOut(data.left_out)}</p>` : null}
    <ul class="brg-list">${live.map(draw)}${linked ? draw(linked) : null}</ul>
    ${total ? html`<div class="brg-head"><${Btn} size="xs" variant="ghost" onClick=${() => c.roundsEarlier(!s.ui.roundsEarlier)} pressed=${!!s.ui.roundsEarlier}>${b.earlier(total)}<//>
      ${closable.length > 1 ? html`<${Btn} size="xs" variant="ghost" title=${b.closeAllTitle} onClick=${() => c.roundClose(closable.map(r => r.id))}>${b.closeAll(closable.length)}<//>` : null}</div>` : null}
    ${s.ui.roundsEarlier ? html`<ul class="brg-list">${over.map(draw)}</ul>
      ${data.more ? html`<${Btn} size="xs" variant="ghost" onClick=${() => c.roundsMore()}>${b.more(data.more)}<//>` : null}` : null}</section>`
}

/** What waits for the person, first on the page; approvals of others' questions have their place in the inbox */
function Needs({ data, c, b }) {
  const wants = (data.rounds ?? []).filter(r => !r.closed_at).flatMap(r => r.recipients).filter(p => p.status === 'needs_you').length
  return html`<div class="brg-needs">
    <span role="status">${data.unread ? html`<strong>${b.unread(data.unread)}</strong>` : null}${wants ? html` <strong>${b.wants(wants)}</strong>` : null}</span>
    <span class="muted small">${b.approvals}</span><${Btn} size="xs" variant="ghost" onClick=${() => c.setPage('briefing')}>${b.toInbox}<//></div>`
}

// ---------------------------------------------------------------- the page

export function BridgesPage({ s, c }) {
  const t = T()
  const b = t.bridges
  const now = s.now || Date.now()
  // read on opening, when anything changed (rev, the same number in every browser tab) and after a restart
  useEffect(() => { c.loadRounds() }, [s.rounds?.rev, s.server?.started_ms])
  const { data, status, error } = s.bridges ?? {}
  // after a press: to what stands in the place of the button that is gone, then to the round. Never away from
  // something else the person went to meanwhile
  const to = s.ui.roundFocus
  useEffect(() => {
    const el = to && document.querySelector(FOCUS_AT[to] ?? `.brg-round-head[data-round="${to}"]`)
    if (!el) return
    const at = document.activeElement
    if (!at || at === document.body || at.closest?.('.brg-ask')) {
      el.focus()
      el.scrollIntoView({ block: 'nearest' })
    }
    c.roundFocused()
  }, [to, s.roundDraft, data])
  if (!data) {
    return html`<div class="col col-page brg"><${FolderBar} s=${s} c=${c} /><section class="panel panel-pad" role="status">${status === 'error' ? html`<p>${b.failed} ${error}</p>
      <${Btn} onClick=${() => c.loadRounds()}>${t.retry}<//>` : html`<p class="muted"><${Spinner} /> ${b.loading}</p>`}</section></div>`
  }
  const dir = data.directory
  const entries = dir?.entries ?? []
  const askable = entries.filter(e => e.can_ask && routeKeyOf(e) && (!isTest(e) || s.ui.roundTests || s.roundDraft.to.includes(routeKeyOf(e))))
  // one that can be asked is asked, without a box to tick; never a test system
  const one = askable.length === 1 && !isTest(askable[0]) ? { entry: askable[0], part: roundParts(dir, [routeKeyOf(askable[0])])[0] } : null
  const parts = one ? [one.part] : roundParts(dir, s.roundDraft.to)
  const noBridge = data.error?.code === 'no_bridge'
  const pane = s.ui.roundPane === 'rounds' ? 'rounds' : 'ask'
  return html`<div class="col col-page brg" data-pane=${pane}>
    <${FolderBar} s=${s} c=${c} />
    <div class="page-head"><h2 class="sec-title">${b.title}</h2><span class="muted small">${b.sub}</span></div>
    <${Needs} data=${data} c=${c} b=${b} />
    ${noBridge ? html`<p class="brg-warn">${b.noBridge}</p>` : data.error || status === 'error' ? html`<p class="brg-warn">${b.listOld}</p>` : null}
    <p class="brg-said" role="status">${s.ui.roundSaid ? b.arrived : ''}</p>
    <div class="brg-switch"><${Segmented} label=${b.pane.label} current=${pane} onPick=${v => c.roundPane(v)}
      values=${[['ask', b.pane.ask], ['rounds', data.unread ? `${b.pane.rounds} (${data.unread})` : b.pane.rounds]]} /></div>
    <div class="brg-grid">
      <div class="brg-left">${entries.length ? html`<${Directory} s=${s} c=${c} dir=${dir} one=${one} now=${now} t=${t} />`
        : data.asking && !dir ? html`<section class="panel panel-pad"><p class="muted"><${Spinner} /> ${b.loading}</p></section>` : html`<${NobodyYet} b=${b} />`}
        <${Here} s=${s} t=${t} /></div>
      ${entries.length || s.roundDraft.text ? html`<${Composer} s=${s} c=${c} parts=${parts} one=${one} ready=${!noBridge} t=${t} />` : null}
      <${Rounds} s=${s} c=${c} data=${data} now=${now} b=${b} />
    </div></div>`
}

// ---------------------------------------------------------------- what the page does (app.js spreads it into ctl)

export const ROUND_DRAFT = 'bridge-cockpit.roundDraft'

/** The controller's part of the page. `rounds(q)`: GET /api/rounds; `act(verb, args)`: the answer, null when
 *  there is none; `refusal(args)`: then the error; `visible()`: whether anybody can see this browser tab */
// what says nothing about whether the question got through
const UNSURE = new Set(['network', 'internal', 'unknown', 'unreadable'])

export function roundActions({ get, set, setUi, load, save, act, rounds, refusal, visible, problem }) {
  let asked = 0
  let shown = 30              // finished rounds asked for (roundsMore)
  let posting = null          // the id whose POST is under way
  let linked = get().ui.roundOpen
  let mine = null            // the question this tab sent or looks for: once it is a round, the page goes there
  let looking = false
  const keep = d => {
    if (d === get().roundDraft) return
    set(s => ({ ...s, roundDraft: d }))
    save(ROUND_DRAFT, JSON.stringify({ text: d.text, to: d.to, id: d.id, sent: d.sent, ...(d.why?.maybe_out ? { why: { code: d.why.code, maybe_out: true, looked: !!d.why.looked } } : {}) }))
  }
  const isNew = id => !!get().bridges.data?.rounds.some(r => r.id === id && r.recipients.some(roundPartNew))
  const send = async ({ id, parts, text }) => {
    if (posting === id) return
    posting = id
    mine = id
    keep({ text, to: parts.map(p => p.to), id, sent: true, why: null })
    setUi({ roundFocus: 'going', roundSaid: false })
    const args = { id, to: parts.map(p => p.key), text }
    let done = null
    try { done = await act('round_ask', args) } finally { posting = null }
    const d = get().roundDraft
    if (!done && d.id === id) {
      // a refusal of the server itself is an answer, nothing went out; without one nobody can tell
      const code = refusal(args)?.code
      const no = code && !UNSURE.has(code)
      keep(no ? { ...d, sent: false, why: null } : roundLost(d))
      if (no) mine = null
      setUi({ roundFocus: no ? 'ask' : 'why' })
    }
    acts.loadRounds()
  }
  const acts = {
    async loadRounds({ fresh = false } = {}) {
      const at = ++asked
      const s0 = get()
      const res = await rounds({ fresh, n: shown, round: s0.roundDraft.id ?? s0.ui.roundOpen })
      if (at !== asked) return          // a later question is on its way: its answer is newer
      const looks = looking
      looking = false
      if (!res.ok) {
        set(s => ({ ...s, bridges: { ...s.bridges, status: 'error', error: problem(res.error) } }))
        return
      }
      set(s => ({ ...s, bridges: { status: 'ok', data: res.data, error: null } }))
      const d = get().roundDraft
      // while its POST is under way the server may not know the question yet
      if (!posting || posting !== d.id) {
        const next = roundAfter(d, res.data)
        keep(looks && next.why?.maybe_out && !res.data.error ? { ...next, why: { ...next.why, looked: true } } : next)
        if (mine && res.data.rounds.some(r => r.id === mine)) {
          setUi({ roundOpen: mine, roundPane: 'rounds', roundFocus: mine, roundSaid: true })
          mine = null
        } else if (mine && next.why && (looks || next.why.code !== d.why?.code)) setUi({ roundFocus: 'why' })
      }
      acts.roundSeen()
    },
    /** A round a link opened is looked at like one opened by a click, once somebody sees this tab */
    roundSeen() {
      if (!linked || !visible() || get().ui.page !== BRIDGES_PAGE || !get().bridges.data) return
      const id = linked
      linked = null
      if (isNew(id)) acts.roundRead(id)
    },
    roundFocused: () => setUi({ roundFocus: null }),
    roundDraft: patch => keep(roundEdit(get().roundDraft, patch)),
    /** Another tab of this browser wrote it: the same draft with the same id here */
    roundDraftFrom: raw => set(s => ({ ...s, roundDraft: roundDraftOf(raw) })),
    roundAnew() {
      mine = null
      keep(roundAnew(get().roundDraft))
      setUi({ roundFocus: 'ask' })
    },
    roundTests: on => setUi({ roundTests: on }),
    roundFind: q => setUi({ roundFind: q }),
    roundPane: pane => setUi({ roundPane: pane }),
    roundsEarlier: on => setUi({ roundsEarlier: on }),
    roundsMore() {
      shown += 50
      return acts.loadRounds()
    },
    /** The dialog: what it shows, with the way to each, is frozen in it and is what goes out. The id is made here and
     *  kept with the draft, so the same question from another tab or after a reload has the same. The draft names the
     *  Bridges and not the ways: when another way answers meanwhile, it is still the same question */
    roundReview(keys) {
      const kept = roundDraftOf(load(ROUND_DRAFT, null))
      const draft = roundEdit(get().roundDraft, { to: keys })
      const same = kept.id && kept.text === draft.text && kept.to.join() === draft.to.join()
      const d = same ? { ...draft, id: kept.id, sent: kept.sent, why: draft.why ?? kept.why } : draft
      const parts = roundParts(get().bridges.data?.directory, d.to)
      if ((roundHeld(d) && !d.why?.looked) || !parts.length || !d.text.trim()) return keep(d)
      const id = d.id ?? roundId()
      keep({ ...d, to: parts.map(p => p.to), id })
      return setUi({ confirm: { kind: 'round', id, text: d.text.trim(), parts, again: !!d.why?.maybe_out } })
    },
    /** The one place a question leaves from: the button of the dialog */
    roundSend() {
      const conf = get().ui.confirm
      if (conf?.kind !== 'round') return undefined
      setUi({ confirm: null, roundPane: 'ask' })       // at once: a second press finds no dialog
      return send({ id: conf.id, parts: conf.parts, text: conf.text })
    },
    /** Nobody can tell whether it went out: read what is there, and nothing else */
    roundLook() {
      const d = get().roundDraft
      if (!d.id || !d.why?.maybe_out) return undefined
      mine = d.id
      looking = true
      return acts.loadRounds()
    },
    roundOpen(id) {
      setUi({ roundOpen: id, roundSaid: false })
      if (id && isNew(id)) acts.roundRead(id)
    },
    roundRead: id => act('round_read', { id }),
    roundClose: ids => act('round_close', { ids }),
    roundPoll: id => act('round_poll', id ? { id } : {}),
  }
  return acts
}
