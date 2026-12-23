// SPDX-License-Identifier: MIT
// The cockpit, the Data rooms page: the rooms of infra/data-rooms/ as tiles, each a plain link into a new tab.
// The list comes with the bootstrap (scripts/lib/data_rooms.py), so a new entry shows after a reload. Nothing here
// contacts a room: the page says where a room is, never whether it answers. Styles: data-rooms.css under .drm.

import { html } from '../vendor/htm-preact-3.1.1.module.js'
import { T } from '../text.js'
import { dataRoomsOf } from './nav.js'
import { Icon } from './parts.js'

function Tile({ r, d }) {
  const body = html`<span class="drm-head"><strong>${r.title}</strong>
      ${r.status === 'planned' ? html`<span class="chip">${d.planned}</span>` : html`<${Icon} name="external" size=${14} />`}</span>
    ${r.summary ? html`<span>${r.summary}</span>` : null}
    <span class="drm-foot muted small"><span>${r.host}</span><span>${d.audience[r.audience] ?? r.audience}</span>
      ${r.sign_in?.length ? html`<span>${d.signInWith(r.sign_in.map(x => d.signIn[x] ?? x).join(d.or))}</span>` : null}</span>`
  return r.status === 'planned' ? html`<div class="panel drm-tile is-planned">${body}</div>`
    : html`<a class="panel drm-tile" href=${r.url} target="_blank" rel="noopener noreferrer" title=${d.opens(r.title)}>${body}</a>`
}

export function DataRoomsPage({ s }) {
  const d = T().dataRooms
  const { rooms, warnings } = dataRoomsOf(s)
  return html`<div class="col col-page drm">
    <div class="page-head"><h2 class="sec-title">${d.tab}</h2><span class="muted small">${d.sub}</span></div>
    ${warnings.length ? html`<div class="drm-warn small"><p>${d.leftOut}</p><ul>${warnings.map(w => html`<li key=${w}><code>${w}</code></li>`)}</ul></div>` : null}
    ${rooms.length ? html`<ul class="drm-grid">${rooms.map(r => html`<li key=${r.id}><${Tile} r=${r} d=${d} /></li>`)}</ul>` : html`<p class="muted">${d.none}</p>`}
  </div>`
}
