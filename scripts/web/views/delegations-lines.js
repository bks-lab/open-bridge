// SPDX-License-Identifier: MIT
// The cockpit, the page "Projects": the open parts of a card, one line each (views/delegations-bands.js Parts). The
// lines are delegations.py's (lib/parts.py open_lines, the same as `task.py parts` prints); nothing is worked out here
// but the words. Styles: delegations.css under .dlg-plist.

import { html } from '../vendor/htm-preact-3.1.1.module.js'
import { T } from '../text.js'
import { Keep, Mark, PULL_DOT, heldWord, isolated, pullWords } from './delegations-bands.js'
import { Dot } from './parts.js'

/** Who works on an open part: the agents named for it or the sessions of the project at work, else nobody */
function whoWords(line) {
  const w = T().delegations.lines
  if (line.who === null || line.who === undefined) return html`<span class="muted">${w.unknown}</span>`
  if (!line.who.length) return html`<span class="muted">${w.nobody}</span>`
  return line.who.map((x, i) => html`<${Keep} key=${i}>${i ? ', ' : ''}${x.kind === 'session' ? `${w.session} ` : ''}${isolated(x.name)}<//>`)
}

/** What an open part waits for, as delegations.py says it (lib/parts.py open_lines): the person with the question, the
 *  CI, the parts it needs by name, a slot, or nothing */
export function waitsWords(line) {
  const base = baseWords(line)
  const x = line.waits ?? { on: null }
  return x.question && x.on !== 'you' ? html`${base}, ${T().delegations.lines.andYou} <span class="dlg-pline-q" title=${x.question}>${isolated(T().delegations.quoted(x.question))}</span>` : base
}

function baseWords(line) {
  const w = T().delegations.lines
  const x = line.waits ?? { on: null }
  const q = x.question ? html`<span class="dlg-pline-q" title=${x.question}>${isolated(T().delegations.quoted(x.question))}</span>` : null
  if (x.on === 'you') return q ? html`${w.you} ${q}` : w.youNoQuestion
  if (x.on === 'ci') return x.ci === 'failing' ? w.red : w.ci
  if (x.on === 'parts') return x.parts.map((p, i) => html`<${Keep} key=${p.id}>${i ? ', ' : ''}<b>${isolated(p.what)}</b><//>`)
  if (x.on === 'slot') return x.holds ? html`<span class="muted">${w.nothing}</span>, ${w.holds} <code>${isolated(x.slot)}</code>` : html`${w.slot} <code>${isolated(x.slot)}</code>`
  return html`<span class="muted">${w.nothing}</span>`
}

/** What else stands on a line, as on a tile: a question put off, an answer given, and what the pull request says
 *  beyond what the line says of its CI already */
function Also(p, line) {
  const d = T().delegations
  if (!p) return null
  const said = line.waits?.on === 'ci' || line.word === 'ci_wait'
  const rows = [p.held ? heldWord(p.held) : null, p.answer ? d.given[p.answer] : null,
    ...pullWords(p).filter(([kind]) => !(said && ['running', 'failing'].includes(kind))).map(([kind, words]) => html`${PULL_DOT[kind] ? html`<${Dot} token=${PULL_DOT[kind]} />` : null}<span data-pull=${kind}>${words}</span>`)].filter(Boolean)
  return rows.map((x, i) => html`<span class="dlg-pline-fact dlg-foot" key=${`also${i}`}>${x}</span>`)
}

/** The open parts of a project, one line each: what, its state in words, who works on it and what it waits for. The
 *  finished ones are counted, not listed. Each line opens the part beside the page */
export function Lines({ card, s, c }) {
  const d = T().delegations
  const w = d.lines
  const l = card.lines ?? { done: card.done, total: card.total, open: [] }
  const picked = card.parts.find(p => `${card.key}/${p.id}` === s.ui.projectPart)?.id ?? null
  return html`<p class="dlg-count small" data-count=${card.key}>${d.done(l.done, l.total)}${l.open.length ? null : html`, <span class="muted">${w.none}</span>`}</p>
    ${l.open.length ? html`<ul class="dlg-plist" aria-label=${d.parts(card.title)}>${l.open.map(x => html`<li key=${x.id}>
      <button type="button" class=${`dlg-pline is-${x.word}${picked === x.id ? ' is-picked' : ''}`} data-part=${x.id} data-u="project-part" aria-haspopup="dialog" onClick=${() => c.projectPart(`${card.key}/${x.id}`)}>
        <span class="dlg-pline-what">${isolated(x.what)}</span>
        <span class="dlg-pline-facts"><span class=${`dlg-state is-${x.word}`}><${Mark} of=${x.word} />${w.state[x.word] ?? d.state[x.word] ?? x.word}</span>
          <span class="dlg-pline-fact"><span class="muted">${w.who}</span> ${whoWords(x)}</span>
          <span class="dlg-pline-fact" data-waits=${x.waits?.on ?? 'nothing'}><span class="muted">${w.waits}</span> ${waitsWords(x)}</span>
          ${Also(card.parts.find(p => p.id === x.id), x)}</span>
      </button></li>`)}</ul>` : null}`
}
