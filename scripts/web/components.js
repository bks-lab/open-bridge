// SPDX-License-Identifier: MIT
// Preact + htm components of the cockpit (contract section 7).
// Rendering goes only through htm templates, so every text is escaped; nothing here
// sets raw HTML. Components read the store snapshot `s` and call the controller `c`;
// they never decide which action applies to a row, the server's model says so.
// This file holds the root (App) and the page router (PageView); every area has its own file under
// views/, which imports what it uses from the others. app.js imports from here only.

import { html, useEffect, useLayoutEffect, useState } from './vendor/htm-preact-3.1.1.module.js'
import { areaScope, cardPlan, indexRows, logLayout, personOf, railOn, sourceSections, triageKey, workKinds, workPageOf } from './logic.js'
import { T } from './text.js'
import { TriageBar } from './triage.js'
import { InnerRoom } from './inner.js'
import { AgentsPage } from './views/agents.js'
import { A2ATrafficPage } from './views/a2a.js'
import { BridgesPage } from './views/bridges.js'
import { DataRoomsPage } from './views/data-rooms.js'
import { DelegationsPage } from './views/delegations.js'
import { ChatPage, QuickChat } from './views/chat.js'
import { RoomsPage } from './views/rooms.js'
import { OrganizeView } from './views/organize.js'
import { ReviewBody, ReviewPage, ReviewStrip } from './views/check.js'
import { DayColumn, WorkSwitch } from './views/day.js'
import { DetailColumn } from './views/detail.js'
import { DossierView } from './views/dossier.js'
import { FlowPage } from './views/flow.js'
import { FolderBar, Header, PageBadge, PageBar } from './views/header.js'
import { AreaBar, HomePage, jumpToTab, useHomeTitle } from './views/home.js'
import {
  A2A_TRAFFIC_PAGE, AGENTS_PAGE, BRIDGES_PAGE, CHAT_PAGE, CHECK_PAGE, DATA_ROOMS_PAGE, DELEGATIONS_PAGE, FILES_PAGE, FLOW_PAGE, JEV_PAGE, SESSIONS_PAGE, SETTINGS_PAGE, START_PAGE, WORKERS_PAGE, agentsInChat, onPageOf, reviewHomeOf,
  headBadgeOf, parentOf, workViewNow,
} from './views/nav.js'
import {
  AuthPanel, BootPanel, ConfirmDialog, HistoryDrawer, InfoDrawer, ItemDrawer, MobileSwitch, NotesDrawer,
  TabsDrawer, Toasts,
} from './views/overlays.js'
import { JevList, KindBar, MachineLines, OverviewBoard, PageCard, PageSection, PageSummary, WorkOrder } from './views/pages.js'
import { PageSearch } from './views/timeline.js'
import { LogHead, LogPage } from './views/logpage.js'
import { Empty, StateLine } from './views/parts.js'
import { SessionsPage, WorkersPage } from './views/sessions.js'
import { SettingsPage } from './views/settings.js'
import { TabView, TabsColumn } from './views/tabs.js'
import { Tour } from './views/tour.js'
import { HintsOverlay } from './views/hints.js'
export { useHomeTitle } from './views/home.js'
export { ROUND_DRAFT, roundActions } from './views/bridges.js'
export { delegationsActions } from './views/delegations.js'
export { quickLive } from './views/chat.js'
export {
  A2A_TRAFFIC_PAGE, AGENTS_PAGE, BRIDGES_PAGE, CHAT_PAGE, CHECK_PAGE, DATA_ROOMS_PAGE, DELEGATIONS_PAGE, FILES_PAGE, FLOW_PAGE, JEV_PAGE, SESSIONS_PAGE, SETTINGS_PAGE, START_PAGE, WORKERS_PAGE, agentsInChat, agentsLanding, chatAreaActions, chatAsWorkspaces,
  morePages, pageOrder, parentOf, workTabOn, workViewNow,
} from './views/nav.js'

// Jev is an optional integration (integrations.typesafe): its page and stylesheet load only once it is
// switched on and has its key, so a Bridge without it never fetches them
let jevPage = null      // the loaded module, or { failed: true }

function useJevPage(enabled) {
  const [, tick] = useState(0)
  useEffect(() => {
    if (!enabled || jevPage) return
    const css = document.createElement('link')
    css.rel = 'stylesheet'
    css.href = 'jev/jev.css'
    document.head.appendChild(css)
    import('./jev/page.js').then(m => { jevPage = m }, () => { jevPage = { failed: true } }).then(() => tick(n => n + 1))
  }, [enabled])
  return jevPage
}

export function PageView({ s, c }) {
  const t = T()
  const jev = useJevPage(!!(s.jev?.enabled && s.jev?.ready))
  if (s.ui.page === START_PAGE) return html`<${HomePage} s=${s} c=${c} />`
  if (s.ui.page === CHECK_PAGE) return html`<${ReviewPage} s=${s} c=${c} />`
  if (s.ui.page === SESSIONS_PAGE) return html`<${SessionsPage} s=${s} c=${c} />`
  if (s.ui.page === WORKERS_PAGE) return html`<${WorkersPage} s=${s} c=${c} />`
  if (s.ui.page === CHAT_PAGE) return s.rooms?.layout === 'workspaces' ? html`<${RoomsPage} s=${s} c=${c} />` : html`<${ChatPage} s=${s} c=${c} />`
  if (s.ui.page === SETTINGS_PAGE) return html`<${SettingsPage} s=${s} c=${c} />`
  if (s.ui.page === A2A_TRAFFIC_PAGE) return html`<${A2ATrafficPage} s=${s} c=${c} />`
  if (s.ui.page === DATA_ROOMS_PAGE) return html`<${DataRoomsPage} s=${s} c=${c} />`
  if (s.ui.page === DELEGATIONS_PAGE) return html`<${DelegationsPage} s=${s} c=${c} />`
  if (s.ui.page === BRIDGES_PAGE) return html`<${BridgesPage} s=${s} c=${c} />`
  // the files tab (round 6c): its search first, a record or the walk through the active ones on a click; it needs
  // no work page, it walks the tasks of the model
  if (s.ui.page === FILES_PAGE) return html`<${DossierView} s=${s} c=${c} />`
  // as cmux without a Bridges page the agents live in the Chat (its A2A area): a stored or stray @agents shows the Chat until the controller moves it there
  if (s.ui.page === AGENTS_PAGE && (s.agents?.peers ?? []).length) return agentsInChat(s) ? html`<${RoomsPage} s=${s} c=${c} />` : html`<${AgentsPage} s=${s} c=${c} />`
  const view = workViewNow(s)
  // Work through (cockpit.flow.enabled) needs none either: it walks every open point of the model
  if (view === 'flow') return html`<${FlowPage} s=${s} c=${c} />`
  const work = view === 'due' ? null : workPageOf(s.model?.pages)
  if (view === 'jev') {
    const JevWork = jev?.JevWork
    // rows only the work page holds (an idea, a debrief point) stay in the picture by their key
    const extra = (work.sections ?? []).flatMap(sec => (s.more[`${work.id}/${sec.id}`]?.items ?? sec.items ?? []).map(triageKey)).filter(Boolean)
    return JevWork ? html`<${JevWork} s=${s} c=${c} page=${work} extra=${extra} top=${html`<${WorkSwitch} s=${s} c=${c} />`} />`
      : html`<div class="col col-page"><${WorkSwitch} s=${s} c=${c} /><div class="panel panel-pad"><p class="muted">${jev?.failed ? t.jevNotReady.load_failed : t.loading}</p></div></div>`
  }
  if (s.ui.page === JEV_PAGE && s.jev?.enabled) {
    const JevPage = jev?.JevPage
    return s.jev.ready && JevPage ? html`<${JevPage} s=${s} c=${c} />` : s.jev.ready ? html`<div class="col col-page"><div class="panel panel-pad"><p class="muted">${jev?.failed ? t.jevNotReady.load_failed : t.loading}</p></div></div>` : html`<div class="col col-page">
      <header class="page-head"><h2 class="detail-title">Jev</h2></header>
      <div class="panel panel-pad"><p><${StateLine} token="warning" strong word=${t.jevNotReady[s.jev.reason] ?? s.jev.reason} /></p>
        <p class="muted small">${t.jevHowTo}</p></div></div>`
  }
  const whole = work ?? (s.model?.pages ?? []).find(p => p.id === s.ui.page)
  if (!whole) return html`<div class="col col-page"><div class="panel panel-pad"><${Empty}>${t.pageEmpty}<//></div></div>`
  // a page with inbox and task rows filters by kind; everything below sees only the chosen sections
  const kinds = workKinds(sourceSections(whole.sections, s, indexRows(s.model)), t.workOrder.kinds)
  const kind = kinds.find(k => k.label === s.ui.workKind) ?? null
  // the task check stands under the tasks label of the page where inbox and tasks stand together; once it
  // has run, its table takes the place of the plain task list
  const home = reviewHomeOf(s)
  const checkHere = !!kind && home?.page === whole.id && home.label === kind.label && s.ui.workView !== 'jev'
  const checked = checkHere && !!s.model?.review?.last
  const seen = new Set(checked ? s.model.review.keys ?? [] : [])
  // a task the check has seen stands in its table; the plain list keeps only the ones it has not seen yet
  const unseen = sec => {
    const items = (s.more[`${whole.id}/${sec.id}`]?.items ?? sec.items ?? []).filter(it => !it.task || !seen.has(`task:${it.task}`))
    return { ...sec, items, total: items.length, more: 0, whole: true }
  }
  const page = kind ? { ...whole, sections: whole.sections.filter(sec => kind.sections.includes(sec.id))
    .map(sec => (checked && sec.kind === 'tasks' ? unseen(sec) : sec)) } : whole
  // the live cards (costs, tokens, noise): after the section the profile names, or at the end of the page
  const cards = cardPlan(page)
  // the order by Jev stands in place of the sections, so a card placed after one moves to the end
  const jevList = !!(page.jev && !work && s.jev?.enabled && s.jev?.ready && s.ui.workView === 'jev' && s.jevOrder[page.id]?.order)
  const card = id => html`<${PageCard} key=${`@${id}`} id=${id} page=${page} s=${s} c=${c} />`
  // the sections with the words a page's search holds (profile `search: true`), '' for none; the log layout draws
  // its main column through it too, with the topic chosen beside the log
  const sections = (q, list = page.sections, topic = null) => list.flatMap(sec => [html`<${PageSection} key=${sec.id} page=${page} section=${sec} s=${s} c=${c} q=${q} topic=${topic} />`,
    ...(cards.after[sec.id] ?? []).map(card)])
  const log = !work && logLayout(page)
  // the log head says its count in words; a plain count beside it would be a second number for the same thing,
  // and a plain ok beside it says again what the tab already says
  // a folder's bar stands on top of the folder page and of each of its sub pages; the folder page names its
  // machines first, a sub page with `overview` gets a head card of its own parts instead of the tiles
  const sub = !!parentOf(s, whole.id)
  // a task or inbox section as a list: the triage bar and the task check stand over it; a taskboard has its own
  // columns and its Tidy up, so a page of taskboards keeps the board at the top (views/taskboard.js)
  const listed = sec => (sec.kind === 'tasks' || sec.kind === 'inbox') && sec.view !== 'taskboard'
  return html`<div class="col col-page">
    ${work ? null : html`<${FolderBar} s=${s} c=${c} />`}
    <header class="page-head">
      ${work ? html`<${WorkSwitch} s=${s} c=${c} />` : log ? html`<${LogHead} page=${page} s=${s} />` : html`<h2 class="detail-title">${page.title}</h2>`}
      ${log && ['count', 'ok'].includes(headBadgeOf(s, whole)?.kind) ? null : html`<${PageBadge} badge=${headBadgeOf(s, whole)} />`}
    </header>
    ${work ? null : html`<${MachineLines} page=${whole} s=${s} c=${c} />`}
    ${page.overview && sub ? html`<${PageSummary} page=${page} s=${s} c=${c} />`
      : page.overview ? html`<${OverviewBoard} page=${page} s=${s} c=${c} />` : null}
    ${kinds.length > 1 ? html`<${KindBar} kinds=${kinds} active=${kind} c=${c} />` : null}
    ${page.sections?.some(listed) ? html`<${TriageBar} s=${s} c=${c} byKey=${indexRows(s.model)}
      more=${whole.sections.filter(listed).filter(sec => (sec.more ?? 0) > 0 && !s.more[`${whole.id}/${sec.id}`]).map(sec => `${whole.id}/${sec.id}`)}
      items=${(kind ? whole.sections.filter(sec => kind.sections.includes(sec.id)) : whole.sections)
        .filter(listed).flatMap(sec => s.more[`${whole.id}/${sec.id}`]?.items ?? sec.items ?? [])} />` : null}
    ${checkHere ? html`<${ReviewBody} s=${s} c=${c} inline />`
      : page.sections?.some(sec => listed(sec) && sec.kind === 'tasks' && (sec.items ?? []).some(it => it.task)) ? html`<${ReviewStrip} s=${s} c=${c} />` : null}
    ${page.jev && !work && s.jev?.enabled && s.jev?.ready ? html`<${WorkOrder} page=${page} s=${s} c=${c} />` : null}
    ${jevList ? html`<${JevList} page=${page} s=${s} c=${c} />`
      : (page.sections ?? []).length && log ? html`<${LogPage} page=${page} s=${s} c=${c} draw=${(list, q, topic) => sections(q, list, topic)} />`
      : (page.sections ?? []).length ? (page.search ? html`<${PageSearch} page=${page} s=${s} c=${c} render=${sections} />` : sections(''))
      : html`<div class="panel panel-pad"><${Empty}>${t.pageEmpty}<//></div>`}
    ${(jevList ? [...Object.values(cards.after).flat(), ...cards.end] : cards.end).map(card)}
  </div>`
}

// ---------------------------------------------------------------- root

export function App({ store, ctl }) {
  const [s, setS] = useState(store.get())
  useLayoutEffect(() => {
    // subscribe, then catch up with whatever changed between the first render and now
    const off = store.subscribe(setS)
    setS(store.get())
    return off
  }, [])
  ctl.setAskFallback = v => store.set(x => ({ ...x, ui: { ...x.ui, askFallback: v } }))
  useHomeTitle(s)
  if (s.boot.status === 'unauthorized') return html`<${AuthPanel} />`
  if (s.boot.status !== 'ok') return html`<${BootPanel} s=${s} c=${ctl} />`
  const byKey = indexRows(s.model)
  // what the page itself shows under the area filter and Work's star; the header, the page tabs with
  // their badges and the detail of a picked row keep the whole state
  const v = areaScope(s)
  const shownKey = v === s ? byKey : indexRows(v.model)
  const onPage = onPageOf(s)
  const layout = s.layout
  // a row of the GitHub list open beside its list (app.js openInfo with beside), on the page it was opened on
  const ghSide = onPage && !!s.ui.info?.beside && s.ui.info.on === s.ui.page
  const peek = onPage && ((s.ui.pageDetail && !!s.ui.selectedKey) || ghSide)
  const pane = onPage && !peek && s.ui.pane === 'detail' ? 'day' : s.ui.pane
  // a wide page that shows sessions itself or needs the width folds the tab column to its header button
  const rail = layout === 'wide' && railOn(s)
  const person = !!personOf(s)     // no tabs on a person's page (access.py), on no width
  const tabsDrawer = !person && (layout === 'medium' || (layout === 'wide' && !rail))
  const showTabsCol = rail || (!person && layout === 'narrow' && pane === 'tabs')
  const main = onPage
    ? html`<${PageView} s=${v} c=${ctl} />${ghSide ? html`<${InfoDrawer} s=${s} c=${ctl} beside />`
      : peek ? html`<${DetailColumn} s=${s} c=${ctl} byKey=${byKey} />` : null}`
    : html`<${DayColumn} s=${v} c=${ctl} byKey=${shownKey} /><${DetailColumn} s=${s} c=${ctl} byKey=${byKey} />`
  // the page tabs keep their own row on every width: in the header of a wide screen they shared the room
  // with the tools, and the widest screen showed the fewest tabs
  return html`<div class="shell">
    <a class="skip" href="#main">${T().skip}</a>
    <${Header} s=${s} c=${ctl} />
    <${PageBar} s=${s} c=${ctl} />
    ${layout === 'narrow' ? html`<${MobileSwitch} s=${s} c=${ctl} />` : null}
    <${AreaBar} s=${s} c=${ctl} />
    <main id="main" class=${`main layout-${layout}${onPage ? ' on-page' : ''}${peek ? ' with-detail' : ''}${layout === 'wide' && !rail ? ' no-rail' : ''}${s.ui.selectedKey ? '' : ' no-pick'}`} data-pane=${pane}>
      ${main}
      ${showTabsCol ? html`<${TabsColumn} s=${v} c=${ctl} byKey=${shownKey} />` : null}
    </main>
    ${tabsDrawer && s.ui.drawer === 'tabs' ? html`<${TabsDrawer} s=${v} c=${ctl} byKey=${shownKey} />` : null}
    ${s.ui.drawer === 'notes' ? html`<${NotesDrawer} s=${s} c=${ctl} />` : null}
    ${s.ui.drawer === 'history' ? html`<${HistoryDrawer} s=${s} c=${ctl} />` : null}
    ${s.ui.drawer === 'item' && s.ui.item ? html`<${ItemDrawer} s=${s} c=${ctl} byKey=${byKey} />` : null}
    ${s.ui.drawer === 'info' && s.ui.info ? html`<${InfoDrawer} s=${s} c=${ctl} />` : null}
    ${s.ui.tabView === '@ask' ? html`<${QuickChat} s=${s} c=${ctl} />` : s.ui.tabView ? html`<${TabView} s=${s} c=${ctl} />` : null}
    ${s.ui.inner ? html`<${InnerRoom} s=${s} c=${ctl} focus=${s.ui.innerFocus} onClose=${ctl.closeInner}
      onTab=${ref => { ctl.closeInner(); jumpToTab(s, ctl, ref) }} />` : null}
    ${s.ui.organize ? html`<${OrganizeView} s=${s} c=${ctl} />` : null}
    <${ConfirmDialog} s=${s} c=${ctl} />
    <${Toasts} s=${s} c=${ctl} />
    <${HintsOverlay} s=${s} c=${ctl} />
    <${Tour} s=${s} c=${ctl} />
  </div>`
}
