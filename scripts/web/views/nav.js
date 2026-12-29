// SPDX-License-Identifier: MIT
// The cockpit, the pages: which tab stands where, which page stands under another (a folder and its places), and the
// fixed page ids.
// The rules every component keeps stand at the head of components.js.

import { aiWaiting, personOf, FILES_PAGE, FLOW_PAGE, areaBadge, checkInFlow, fieldsBeside, fieldsClose, fieldsDrop, fieldsHold, fieldsLayout, fieldsOf, fieldsPick, fieldsSwap, fieldsTopic, fieldsWall, filesOn, homeCatalog, homeChosen, isCheckoffPage, jobCounts, listedChats, reviewHome, roomToKeep, sessionsInFlow, subPageTile, walkRefs, wantsYou, workPageOf, workViewIn, workViewsIn } from '../logic.js'
import { T } from '../text.js'

// the Jev page's id; it has no tab, the settings lead to it (views/settings.js), and components.js loads the page
// itself only when Jev is switched on
export const JEV_PAGE = '@jev'
export const ASK_MAX = 4000
export const TAB_MSG_MAX = 2000     // the 'text' check of SPECIAL_KINDS in actions.py (tab_send in actions_tabs.py)
export const CHECK_PAGE = '@check'      // the task check's own page; profile pages never start with @
// the live sessions; where Work through lists them in Running now (logic.js sessionsInFlow) the page has no tab and
// every way to it leads there (app.js setPage)
export const SESSIONS_PAGE = '@sessions'
export const WORKERS_PAGE = '@workers'
export const CHAT_PAGE = '@chat'
export const AGENTS_PAGE = '@agents'
// the A2A traffic tab (views/a2a.js): what went in and out over A2A, from this Bridge's journal
export const A2A_TRAFFIC_PAGE = '@a2a-traffic'
// the Bridges page (views/bridges.js): who can be asked, one question to several, what came back
export const BRIDGES_PAGE = '@bridges'
// the page "Projects" (views/delegations.js): the tasks several agents build, part by part
export const DELEGATIONS_PAGE = '@delegations'
// the Data Rooms page (views/data-rooms.js): the rooms of infra/data-rooms/ and what is open in them
export const DATA_ROOMS_PAGE = '@data-rooms'
export const START_PAGE = '@start'     // the start screen: greeting, projects, cards that lead into the work
export const SETTINGS_PAGE = '@settings'   // the cockpit's own settings, always there, always behind More
// the id the Work through page had before it became a view of the work tab (flow.js); app.js leads it there
export { FLOW_PAGE }
// the files tab beside Work (views/dossier.js), where every link that opens a task's file leads (round 6c)
export { FILES_PAGE }

/** Whether the A2A traffic tab stands behind More: the server says so at bootstrap (a2a_traffic.py available),
 *  where the Bridge knows a peer, runs an agent or already has a journal */
export const a2aTrafficOn = s => !!s?.boot?.config?.a2a_traffic

/** The count on the A2A traffic tab: what waits on me in the journal (a2a_journal.py kpis), once the tab was read */
export const a2aTabCount = s => s?.a2a?.data?.kpis?.me?.n ?? 0

/** Whether the Bridges page stands behind More: the server knows a peer, a broker or another Bridge (rounds.py available) */
export const bridgesOn = s => !!s?.boot?.config?.bridges

/** The data rooms of the bootstrap, and the entries left out; a person's page names none (access.py) */
export const dataRoomsOf = s => ({ rooms: s?.boot?.config?.data_rooms?.rooms ?? [], warnings: s?.boot?.config?.data_rooms?.warnings ?? [] })

/** Whether the Data rooms page stands behind More: this Bridge knows a room, or an entry that cannot be read */
export const dataRoomsOn = s => { const d = dataRoomsOf(s); return d.rooms.length + d.warnings.length > 0 }

/** The count on its tab: answers nobody looked at yet, the same in every browser tab (state.rounds) */
export const bridgesTabCount = s => s?.rounds?.unread ?? 0

/** What is open in the rooms (briefing.py room_sections): the page of group `rooms`, which has no tab of its own */
export const roomsPageOf = s => (s?.model?.pages ?? []).find(p => p.group === 'rooms') ?? null

/** A row that waits on you: the room's script marks it so (docs/data-rooms.md), everything else is only listed */
export const roomRowWaits = it => it.tone === 'warn' || it.tone === 'bad'

/** The count on the Data Rooms tab: what waits on you in the rooms that say so */
export const dataRoomsTabCount = s => (roomsPageOf(s)?.sections ?? []).reduce((n, sec) => n + (sec.items ?? []).filter(roomRowWaits).length, 0)

/** Whether the Chat is laid out as cmux (cockpit.chat_layout: workspaces) */
export const chatAsWorkspaces = s => s?.rooms?.layout === 'workspaces'

/** Whether an open task has parts, and how many of their questions wait for the person (delegations.py state) */
export const delegationsOn = s => !!s?.delegations?.on && !personOf(s)
/** No project yet, but a terminal that can start one: the page stands behind More, for its button "New project" */
export const delegationsOffered = s => !delegationsOn(s) && !personOf(s) && !!s?.driver?.caps?.includes?.('launch')
export const delegationsTabCount = s => s?.delegations?.waiting ?? 0

/** What the start page offers and what stands on it in this state (logic.js homeCatalog, homeChosen): the one reading
 *  of every view that draws or saves the stations, so the start page and Settings agree */
export function startOf(s) {
  return { catalog: homeCatalog(s.model, { workers: s.workers?.status !== 'none', projects: delegationsOn(s) }),
    chosen: homeChosen(s.model, s.home, { workTab: workTabOn(s) }) }
}
/** Whether the A2A agents live in the Chat as cmux: only without a Bridges page, which else is their place */
export const agentsInChat = s => chatAsWorkspaces(s) && !bridgesOn(s)

/** The fixed pages that stand under another fixed page, by their parent: they have no tab, the parent's bar and menu
 *  open them (folderPlaces). What came in over A2A belongs to the Bridges, the live sessions to the Chat, the task
 *  check to the Files. A person's page (access.py) has no folders */
function fixedSubs(s, id) {
  if (personOf(s)) return []
  if (id === BRIDGES_PAGE && bridgesOn(s)) return [...((s.agents?.peers ?? []).length ? [AGENTS_PAGE] : []), ...(a2aTrafficOn(s) ? [A2A_TRAFFIC_PAGE] : [])]
  if (id === CHAT_PAGE) return sessionsInFlow(s) ? [] : [SESSIONS_PAGE]
  if (id === FILES_PAGE && filesOn(s)) return reviewHomeOf(s) || checkInFlow(s) ? [] : [CHECK_PAGE]
  return []
}
const FIXED_FOLDERS = [BRIDGES_PAGE, CHAT_PAGE, FILES_PAGE]

/** The name of a fixed folder's own place in its bar, and of its sub pages */
function fixedLabel(id) {
  const t = T()
  return { [BRIDGES_PAGE]: t.folderAsk, [AGENTS_PAGE]: t.folderTalks, [A2A_TRAFFIC_PAGE]: t.folderTraffic, [CHAT_PAGE]: t.chatTab,
    [SESSIONS_PAGE]: t.sessionsTab, [FILES_PAGE]: t.filesTab, [CHECK_PAGE]: t.reviewTab }[id]
}

/** What stands out on a sub page of a fixed folder: its count, amber where it waits on you */
function fixedMark(s, id) {
  const n = id === SESSIONS_PAGE ? aiWaiting(s.model?.returns, s.tabs?.tabs, s.now || Date.now())
    : id === BRIDGES_PAGE ? bridgesTabCount(s) : id === A2A_TRAFFIC_PAGE ? a2aTabCount(s)
    : id === AGENTS_PAGE ? (s.agents?.convs ?? []).filter(x => !x.running && x.turns?.at(-1)?.waiting).length
    : id === CHECK_PAGE ? s.model?.review?.last?.to_close ?? 0 : 0
  return { tone: n ? 'warning' : 'on-surface-muted', note: n ? String(n) : null }
}

/** Open an agent tab in the cockpit: as cmux its room in the Chat (as flowrun.js SessionCards does), else the
 *  tab's window. Used where a question or a job went on in a tab (round 6d); the terminal is the second way */
export function openTabRoom(s, c, ref) {
  if (!chatAsWorkspaces(s)) return c.openTabView(ref)
  c.closeTabView()
  c.setPage(CHAT_PAGE)
  c.pickRoom({ kind: 'tab', id: ref })
}

/** Open what a tab came from (logic.js tabOrigin, round 6d C5): its question in the Chat, its job on the
 *  Workers page, its inbox item or task in the drawer */
export function openOrigin(s, c, from) {
  if (from.kind === 'ask') {
    c.pickQuick(from.conv)
    c.pickRoom({ kind: 'chat' })
  } else if (from.kind === 'job') {
    c.setPage(WORKERS_PAGE)
  } else {
    c.openItem(from.key, from.kind === 'task' ? { task: from.key.slice(5), title: from.title } : { title: from.title })
  }
}

/** The name of the way to the live sessions, as the place it opens: Running now where Work through lists them
 *  (logic.js sessionsInFlow), else the Sessions tab */
export const sessionsName = s => (sessionsInFlow(s) ? T().flow.run.label : T().sessionsTab)

/** The area the Chat as cmux shows: Work (the workspaces, tabs and chats) or A2A (the agents). A2A only where
 *  a peer exists; a stored choice without one, or in the classic layout, shows Work */
export function chatAreaOf(s) {
  return agentsInChat(s) && s.ui?.chatArea === 'a2a' && (s.agents?.peers ?? []).length ? 'a2a' : 'work'
}

/** The A2A area as a patch of ui where the Chat can show it (the workspaces layout, a peer), else none: a
 *  choice it cannot show is not kept, or a peer that turns up later would open the Chat on A2A unasked */
export function a2aArea(s) {
  return agentsInChat(s) && (s.agents?.peers ?? []).length ? { chatArea: 'a2a' } : {}
}

/** Where a way to an agent leads (a conversation, a card on the start page, the band, a stored page): the
 *  A2A area of the Chat where the agents live in it (agentsInChat), else the Agents page. The patch of ui it sets */
export function agentsLanding(s) {
  return agentsInChat(s) ? { page: CHAT_PAGE, ...a2aArea(s) } : { page: AGENTS_PAGE }
}

/** The controller's actions of the Chat's areas and of the ways to an agent, on a store: get() the state,
 *  setUi(patch), save(key, value) for this browser, now() the clock. app.js spreads them into ctl; they
 *  stand here so a test drives them on a small store of its own */
export function chatAreaActions({ get, setUi, save, now = () => Date.now(), jump = null }) {
  // a patch that changes the area keeps it in this browser too
  const apply = patch => {
    if (patch.chatArea && patch.chatArea !== get().ui?.chatArea) save('bridge-cockpit.chatArea', patch.chatArea)
    setUi(patch)
  }
  // a room of the work (a tab, a workspace, a Bridge, a chat) shows on the Work area: an A2A area left
  // open in this browser would hide it. This browser keeps it, so the Chat opens there again (round 6d C3)
  const room = (r, more = {}) => {
    const kept = roomToKeep(r)
    if (kept) save('bridge-cockpit.chatRoom', kept)
    const f = r?.kind === 'tab' ? { fields: keepFields(fieldsPick(fields(), r.id)) } : {}
    apply({ room: r, ...more, ...f, chatArea: 'work' })
  }
  // the fields of the Chat, with the room open now in one of them; this browser keeps them
  const fields = () => { const r = get().ui?.room; return fieldsOf(get().ui?.fields, r?.kind === 'tab' ? r.id : null) }
  const keepFields = f => { save('bridge-cockpit.chatFields', JSON.stringify(f)); return f }
  // the active field's tab is the room, so the list, the bar and Zum Thema follow the click
  const putFields = f => {
    const ref = f.panes[f.active]
    apply({ fields: keepFields(f), ...(typeof ref === 'string' ? { room: { kind: 'tab', id: ref } } : {}) })
  }
  return {
    fieldFocus: i => { const f = fields(); if (f.active !== i) putFields({ ...f, active: i }) },
    fieldLayout: id => {
      const f = fields()
      const tabs = get().tabs?.tabs ?? []
      const open = tabs.find(x => x.ref === get().ui?.room?.id)
      putFields(fieldsLayout(f, id, [...tabs.filter(x => x.workspace === open?.workspace), ...tabs.filter(wantsYou)].map(x => x.ref)))
    },
    fieldSwap: (a, b) => { if (a !== b) putFields(fieldsSwap(fields(), a, b)) },
    fieldClose: i => putFields(fieldsClose(fields(), i)),
    fieldTopic: () => putFields(fieldsTopic(fields())),
    fieldHold: (i, ref) => putFields(fieldsHold(fields(), i, ref)),
    fieldDrop: (i, ref) => putFields(fieldsDrop(fields(), i, ref)),
    fieldBeside: ref => putFields(fieldsBeside(fields(), ref)),
    fieldSplit: at => putFields({ ...fields(), split: Math.min(75, Math.max(25, at)) }),
    fieldsFull: () => apply({ fieldsFull: !get().ui?.fieldsFull }),
    setChatFind: q => apply({ chatFind: q }),
    setLink: (k, v) => { const link = { ...get().ui?.link, [k]: v }; save('bridge-cockpit.chatLink', JSON.stringify(link)); apply({ link }) },
    fieldWall: refs => putFields(fieldsWall(fields(), refs)),
    newChat: dialog => apply({ newChat: dialog }),
    togglePin: ref => {
      const pins = get().ui?.pins ?? []
      const next = pins.includes(ref) ? pins.filter(x => x !== ref) : [...pins, ref]
      save('bridge-cockpit.chatPins', JSON.stringify(next))
      apply({ pins: next })
    },
    toggleBell: ref => { const b = { ...get().ui?.bells }; if (b[ref]) delete b[ref]; else b[ref] = true; apply({ bells: b }) },
    // the area the Chat as cmux shows: its work or the A2A agents
    setChatArea: area => apply({ chatArea: area === 'a2a' && a2aArea(get()).chatArea ? 'a2a' : 'work' }),
    // the pick of an agent (a card, a row on the start page) opens its latest conversation; as cmux on the
    // Chat's A2A area, where its card stands
    pickAgent: peer => {
      const s = get()
      const latest = listedChats(s.agents?.convs, s.agents?.keep_hours, now()).filter(x => x.peer === peer)
        .sort((a, b) => (b.last_ms ?? 0) - (a.last_ms ?? 0))[0]
      apply({ agentPeer: peer, agentConv: latest?.id ?? null, ...a2aArea(s) })
    },
    // the Agents page, or as cmux the Chat on its A2A area (agentsLanding)
    openAgentConv: conv => {
      const s = get()
      const c = (s.agents?.convs ?? []).find(x => x.id === conv)
      const to = agentsLanding(s)
      save('bridge-cockpit.page', to.page)
      apply({ ...to, tabView: null, agentConv: conv, agentPeer: c?.peer ?? null })
    },
    // the page setPage opens for an id: as cmux the agents have no page, their way (the band, a card, a
    // stored page) opens the Chat on its A2A area
    pageFor: id => {
      const s = get()
      if (id !== AGENTS_PAGE || !agentsInChat(s)) return id
      const { page, ...area } = agentsLanding(s)
      if (area.chatArea) apply(area)
      return page
    },
    // the chat as cmux: what the right side shows ({ kind: 'ws' | 'tab' | 'chat' | 'bridge', id })
    pickRoom: r => {
      room(r, r?.kind === 'tab' ? { tabWalk: walkRefs(get().tabs?.tabs) } : {})
      if (r?.kind === 'tab' && get().ui?.link?.jump && !(get().tabs?.tabs ?? []).find(x => x.ref === r.id)?.front) jump?.(r.id)
    },
    // the walk through the tabs that want you, from the first of these refs (Work through, the waiting tabs)
    walkFrom: refs => { if (refs?.length) room({ kind: 'tab', id: refs[0] }, { tabWalk: refs }) },
    walkTab: (ref, { focus = false } = {}) => { if (ref) room({ kind: 'tab', id: ref }, { walkFocus: focus }) },
  }
}

/** The page the task check stands on, when inbox and tasks share one (then the check has no tab of its own); the
 *  work page only while the work tab offers By source and not Work through (there the check stands, checkInFlow),
 *  else the check is a tab again */
export function reviewHomeOf(s) {
  return reviewHome(s.model?.pages, T().workOrder.kinds, workViewsIn(s), workTabOn(s))
}

/** The sub pages a page names (`under:` in the profile, `subs` from briefing_view.pages), in their order: the
 *  pages the model carries, and the Workers page where a worker view exists. A page without a tab names none */
export function subPagesOf(s, id) {
  if (FIXED_FOLDERS.includes(id)) return fixedSubs(s, id)
  const pages = s?.model?.pages ?? []
  const page = pages.find(p => p.id === id)
  if (!page || page.under || page.group === 'day' || page.group === 'work' || page.group === 'settings' || page.group === 'rooms') return []
  return (page.subs ?? []).filter(x => (x === WORKERS_PAGE ? s.workers?.status !== 'none' : x !== id && pages.some(p => p.id === x)))
}

/** The page a sub page stands under, or null: the sub page has no tab of its own, the parent's tab stays lit while
 *  it is open, and the bar of the folder stands on both (views/header.js FolderBar). A parent the model does not
 *  carry leaves the page its own tab */
export function parentOf(s, id) {
  const fixed = FIXED_FOLDERS.find(p => p !== id && fixedSubs(s, p).includes(id))
  if (fixed) return fixed
  return (s?.model?.pages ?? []).find(p => p.id !== id && subPagesOf(s, p.id).includes(id))?.id ?? null
}

/** The folder a page belongs to: the page itself where it names sub pages, else the page it stands under, else null */
export function folderOf(s, id = s?.ui?.page) {
  return subPagesOf(s, id).length ? id : parentOf(s, id)
}

/** The places of a folder for its bar and its tab's menu: the folder page first (its overview), then its sub pages,
 *  each with a mark: `tone` for its dot and a short `note` ("3 down", "4 warnings") only where something stands out.
 *  Red with an outage or a finding, orange with warnings (logic.js subPageTile), green on a live all clear */
export function folderPlaces(s, id) {
  const t = T()
  const pages = s?.model?.pages ?? []
  const page = pages.find(p => p.id === id)
  const subs = subPagesOf(s, id)
  if (subs.length && FIXED_FOLDERS.includes(id)) return [id, ...subs].map(x => ({ id: x, label: fixedLabel(x), ...fixedMark(s, x) }))
  if (!page || !subs.length) return []
  const own = page.badge?.kind === 'bad' ? { tone: 'danger', note: t.folderFindings(page.badge.n) }
    : { tone: page.badge?.kind === 'ok' ? 'success' : 'on-surface-muted', note: null }
  return [{ id, label: t.folderOverview, ...own }, ...subs.map(x => {
    if (x === WORKERS_PAGE) {
      const j = jobCounts(s.workers?.data)
      return { id: x, label: t.workersTab, tone: j.failing ? 'danger' : j.upkeep ? 'on-surface-muted' : 'success',
        note: j.failing ? t.folderOutages(j.failing) : null, title: t.overviewWorkers(j.ok, j.all, j.failing, j.upkeep) }
    }
    const sub = pages.find(p => p.id === x)
    const tile = subPageTile(sub)
    const note = tile.error ? t.folderUnreadable : tile.tone === 'danger' ? t.folderFindings(tile.big)
      : tile.tone === 'warning' ? t.folderWarnings(tile.big) : null
    return { id: x, label: sub.title, tone: tile.tone === 'neutral' ? 'on-surface-muted' : tile.tone, note,
      title: tile.warnIn ? t.subPageWarn(tile.big, tile.warnIn) : tile.error ? t.unreadable(tile.note) : tile.note ?? undefined }
  })]
}

/** A page's badge in the bar: its own, or red with every finding of its sub pages and the outages of the Workers
 *  page under it, so their alarm still shows on the one tab left. Upkeep of the workers never colours it */
export function tabBadgeOf(s, page) {
  const subs = subPagesOf(s, page?.id)
  if (!subs.length) return areaBadge(s, page)
  const pages = s.model?.pages ?? []
  const badOf = p => (p?.badge?.kind === 'bad' ? p.badge.n : 0)
  const bad = badOf(page) + subs.reduce((n, id) => n + (id === WORKERS_PAGE ? jobCounts(s.workers?.data).failing
    : badOf(pages.find(p => p.id === id))), 0)
  return bad > 0 ? { kind: 'bad', n: bad } : areaBadge(s, page)
}

/** The badge beside a page's title: its tab's, but a sub page's plain "ok" only on a live all clear (an alarm
 *  section that reports nothing, logic.js subPageTile): rows nothing measures live never make a page look in order */
export function headBadgeOf(s, page) {
  const badge = tabBadgeOf(s, page)
  return badge?.kind === 'ok' && parentOf(s, page?.id) && subPageTile(page).tone !== 'success' ? { kind: 'none' } : badge
}

/** Every page with whether it stands behind More: the fixed pages, then the profile's. The system
 *  views (Workers, Data Rooms, Bridges) and profile pages with `group: more` go behind More */
/** Whether the work tab stands in the bar (cockpit.work_tab; the state names it only when it is off) */
export const workTabOn = s => s.work?.tab !== false

/** Whether the Chat tab stands in the bar (cockpit.chat_tab; the state names it only when it is off). Off, the page
 *  itself still opens where a way needs it: a waiting tab, a question that went on in the chat */
export const chatTabOn = s => s.rooms?.tab !== false

function pageList(s) {
  // In front the few tabs of every day: Start, Today, the files right after it (filesOn: a tab of their own since
  // round 6c), Chat and the profile's main pages (Work, Operations).
  // Work through (cockpit.flow.enabled) is a view of the work tab, no tab of its own.
  // Everything else stands behind them and folds behind More only when the bar has no room for it.
  // The Workers tab only where a worker view exists. Sessions, the A2A agents, the A2A traffic and the task check stand
  // under the Chat, the Bridges and the Files (fixedSubs) and have a tab only where that parent is missing; Work through
  // holds the sessions and the check itself (sessionsInFlow, checkInFlow). Jev has no tab, the settings lead to it;
  // a page of group `day` has no tab, its sections stand under the day list of Today (DayColumn); a page of group
  // `settings` (the Setup page) has none either, it stands in Settings, Setup, whose tab carries its count; a sub page
  // (parentOf: a profile page with `under:`, or the Workers page placed under one) has none either, the bar of
  // its folder and the menu at its parent's tab open it; Settings is the last of all
  // a person (access.py): the tabs the server names, the rest would stand empty for them
  const person = personOf(s)
  if (person) return person.pages.map(id => ({ id }))
  // cockpit.work_tab: false takes the work tab out of the bar (the start page still leads into it): a page with a
  // check-off block stands in its place, and what Work through would hold (sessions, the check) has its tab again
  const work = workTabOn(s)
  const isBlock = p => !work && isCheckoffPage(p)
  const pages = (s.model?.pages ?? []).filter(p => p.group !== 'day' && p.group !== 'work' && p.group !== 'settings' && p.group !== 'rooms' && !parentOf(s, p.id))
  // a fixed page behind More, unless it stands under another one (fixedSubs)
  const tab = (id, on) => (on && !parentOf(s, id) ? [{ id, more: true }] : [])
  return [{ id: START_PAGE }, ...(work ? [{ id: 'briefing' }] : pages.filter(isBlock).map(p => ({ id: p.id }))), ...(delegationsOn(s) ? [{ id: DELEGATIONS_PAGE }] : []), ...(filesOn(s) ? [{ id: FILES_PAGE }] : []), ...(chatTabOn(s) ? [{ id: CHAT_PAGE }] : []), ...tab(SESSIONS_PAGE, !sessionsInFlow(s)),
    ...(delegationsOffered(s) ? [{ id: DELEGATIONS_PAGE, more: true }] : []),
    ...(s.workers?.status === 'none' || parentOf(s, WORKERS_PAGE) ? [] : [{ id: WORKERS_PAGE, more: true }]),
    ...tab(AGENTS_PAGE, (s.agents?.peers ?? []).length && !agentsInChat(s)),
    ...(dataRoomsOn(s) ? [{ id: DATA_ROOMS_PAGE, more: true }] : []),
    ...(bridgesOn(s) ? [{ id: BRIDGES_PAGE, more: true }] : []),
    ...tab(A2A_TRAFFIC_PAGE, a2aTrafficOn(s)), ...tab(CHECK_PAGE, !reviewHomeOf(s) && !checkInFlow(s)),
    ...pages.filter(p => !isBlock(p))
      .map(p => ({ id: p.id, more: p.group === 'more' })),
    { id: SETTINGS_PAGE, more: true }]
}

/** The name of the briefing's tab: the title of the work page where one folds into it, else Today */
export function briefingTitle(s) {
  return workPageOf(s.model?.pages)?.title || T().briefing
}

/** The view the briefing's tab shows: what is due, by source, by Jev or Work through (logic.js workViewIn; the
 *  files are a tab of their own, FILES_PAGE); on any other tab what is due, so nothing there changes */
export function workViewNow(s) {
  return s.ui?.page === 'briefing' ? workViewIn(s) : 'due'
}

/** Whether the main area shows a page rather than the day's three columns */
export const onPageOf = s => s.ui.page !== 'briefing' || workViewNow(s) !== 'due'

/** Every page in tab bar order: the tabs in front, then those behind More. Alt 1 to Alt 9 follow this order */
/** Every page a way may name: the tabs and what stands under them */
export const openPages = s => pageOrder(s).flatMap(id => [id, ...subPagesOf(s, id)])

export function pageOrder(s) {
  const list = pageList(s)
  return [...list.filter(p => !p.more), ...list.filter(p => p.more)].map(p => p.id)
}

/** The tab that is lit while a page is open: its parent's for a sub page, else its own */
export function litTab(s) {
  return parentOf(s, s.ui?.page) ?? s.ui?.page
}

/** The pages behind the bar's More menu */
export function morePages(s) {
  return new Set(pageList(s).filter(p => p.more).map(p => p.id))
}
