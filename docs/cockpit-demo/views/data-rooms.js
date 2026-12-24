// SPDX-License-Identifier: MIT
// The cockpit, the Data Rooms page: the rooms of infra/data-rooms/ as tiles, each a plain link into a new tab, and
// under them what is open in the rooms that say how to ask them (`items`, docs/data-rooms.md), over all rooms: first
// what waits on you, then the rows under the headings their scripts gave them. The tiles come with the bootstrap
// (scripts/lib/data_rooms.py), the rows with the model as the page of group `rooms` (briefing.py room_sections).
// A tile says where a room is, never whether it answers; a room that was asked and failed says so on its tile.
// Styles: data-rooms.css under .drm.

import { html, useState } from '../vendor/htm-preact-3.1.1.module.js'
import { T } from '../text.js'
import { dataRoomsOf, roomRowWaits, roomsPageOf } from './nav.js'
import { ResTile } from './pages.js'
import { Btn, Empty, Icon, StateLine } from './parts.js'

const SHOWN = 12          // rows of a heading before "show all"
const SEARCH_FROM = 9     // rows; fewer are seen at a glance
const ROOM = 'cockpit-room-'

function Tile({ r, d, sec }) {
  const waits = (sec?.items ?? []).filter(roomRowWaits).length
  const failed = sec?.status === 'error'
  const body = html`<span class="drm-head"><strong>${r.title}</strong>
      ${r.status === 'planned' ? html`<span class="chip">${d.planned}</span>` : html`<${Icon} name="external" size=${14} />`}</span>
    ${r.summary ? html`<span>${r.summary}</span>` : null}
    ${failed ? html`<span class="small" title=${sec.reason || undefined}><${StateLine} token="warning" word=${d.failed} /></span>`
      : waits ? html`<span class="small"><${StateLine} token="warning" strong word=${d.waiting(waits)} /></span>` : null}
    <span class="drm-foot muted small"><span>${r.host}</span><span>${d.audience[r.audience] ?? r.audience}</span>
      ${r.sign_in?.length ? html`<span>${d.signInWith(r.sign_in.map(x => d.signIn[x] ?? x).join(d.or))}</span>` : null}</span>`
  return r.status === 'planned' ? html`<div class="panel drm-tile is-planned">${body}</div>`
    : html`<a class="panel drm-tile" href=${r.url} target="_blank" rel="noopener noreferrer" title=${d.opens(r.title)}>${body}</a>`
}

const rowWords = x => [x.room, x.it.title, x.it.detail, ...Object.values(x.it.tags ?? {})].join(' ').toLowerCase()

/** The rows of every asked room under one search: what waits on you, then each heading of the scripts */
function Open({ page, d, s, c }) {
  const [q, setQ] = useState('')
  const [all, setAll] = useState({})
  const rows = page.sections.flatMap(sec => (sec.items ?? []).map(it => ({ it, sec: sec.id, room: sec.title })))
  const asked = page.sections.filter(sec => sec.status === 'ok')
  const words = q.trim().toLowerCase().split(/\s+/).filter(Boolean)
  const hits = rows.filter(x => words.every(w => rowWords(x).includes(w)))
  const mine = hits.filter(x => roomRowWaits(x.it))
  const rest = hits.filter(x => !roomRowWaits(x.it))
  const newest = list => [...list].sort((a, b) => String(b.it.at ?? '').localeCompare(String(a.it.at ?? '')))
  const lanes = [{ key: '', title: d.you, rows: newest(mine) }, ...[...new Set(rest.map(x => x.it.group ?? ''))]
    .map(g => ({ key: `g:${g}`, title: g || d.more, rows: newest(rest.filter(x => (x.it.group ?? '') === g)) }))]
  return html`
    ${rows.length >= SEARCH_FROM ? html`<input type="search" class="input drm-find" value=${q} placeholder=${d.find} aria-label=${d.find}
      onInput=${e => setQ(e.currentTarget.value)} />` : null}
    ${words.length && !hits.length ? html`<${Empty}>${T().filterNone}<//>` : lanes.map(l => {
      if (!l.rows.length) return l.key || words.length || !asked.length ? null : html`<section class="panel psec psec-quiet" key="you">
        <h3 class="sec-title">${d.you}</h3><${StateLine} token="success" word=${d.nothing} /></section>`
      const shown = all[l.key] || words.length ? l.rows : l.rows.slice(0, SHOWN)
      return html`<section class="drm-lane" key=${l.key || 'you'}>
        <h3 class="sec-title">${l.title} <span class="sec-count mono">${l.rows.length}</span></h3>
        <div class="rtiles">${shown.map((x, i) => html`<div class="drm-row" key=${`${x.sec}/${x.it.index}`}><span class="chip">${x.room}</span>
          <${ResTile} it=${x.it} i=${i} page=${page.id} section=${x.sec} c=${c} services=${null} s=${s} steps="buttons" /></div>`)}</div>
        ${shown.length < l.rows.length ? html`<${Btn} size="xs" variant="ghost" icon="chevronDown" onClick=${() => setAll({ ...all, [l.key]: true })}>${T().btnMore(l.rows.length - shown.length)}<//>` : null}
      </section>` })}`
}

export function DataRoomsPage({ s, c }) {
  const d = T().dataRooms
  const { rooms, warnings } = dataRoomsOf(s)
  const page = roomsPageOf(s)
  const secOf = r => page?.sections.find(x => x.id === `${ROOM}${r.id}`)
  return html`<div class="col col-page drm">
    <div class="page-head"><h2 class="sec-title">${d.tab}</h2><span class="muted small">${d.sub}</span></div>
    ${warnings.length ? html`<div class="drm-warn small"><p>${d.leftOut}</p><ul>${warnings.map(w => html`<li key=${w}><code>${w}</code></li>`)}</ul></div>` : null}
    ${rooms.length ? html`<ul class="drm-grid">${rooms.map(r => html`<li key=${r.id}><${Tile} r=${r} d=${d} sec=${secOf(r)} /></li>`)}</ul>` : html`<p class="muted">${d.none}</p>`}
    ${page ? html`<${Open} page=${page} d=${d} s=${s} c=${c} />` : null}
  </div>`
}
