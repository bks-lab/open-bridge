// SPDX-License-Identifier: MIT
// Entry of the cockpit: bootstrap, one small store, the live event
// stream, the controller the components call, keyboard handling and the routing
// between the Briefing and the profile pages.
//
// The server owns the domain: it decides sections, actions, waiting tabs and what is
// approvable. This file keeps only view state (selection, picked rows, expanded
// sections, page, theme, drawers) and sends verbs.

import { html, render } from './vendor/htm-preact-3.1.1.module.js'
import { createApi } from './api.js'
import { A2A_TRAFFIC_PAGE, AGENTS_PAGE, App, BRIDGES_PAGE, CHAT_PAGE, CHECK_PAGE, DATA_ROOMS_PAGE, DELEGATIONS_PAGE, ROUND_DRAFT, SETTINGS_PAGE, START_PAGE, WORKERS_PAGE, agentsLanding, agentsInChat, JEV_PAGE, chatAreaActions, chatAsWorkspaces, delegationsActions, pageOrder, parentOf, quickLive, roundActions, workTabOn } from './components.js'
import {
  CONN_GRACE_MS, DAY, alertToasts, dismissState, giveTwin, notesOpenedState, pushNoteState, actionFailNote, replyRefusal, attentionTabs, createFailNote, createLoaders, displayedRows, errorText, freshMore, indexRows, invalidateDetails,
  isTypingTarget, isoDate, themeOverride, modalKeyAllowed, createWithBusy, createToastTimers, letterShortcut, planBusy, toastLinger, reviewHome, nextMonday, parseShortcut, planShortcut, railOn, railShown, rowByNumber, short, startRefusal,
  backOnline, codeSeen, reloadSafe, personOf, upsertRecord, addFeed, feedEvents, workersDue, setAreaAliases, setAreaTags, areaOfWord, workPageOf, jevInWork, withLaunch, routesToFetch, newerTicker, tickerRemember,
  applyQuickLive, quickLiveSnapshot, whenShown, pruneAnswered, organizeGroups, organizeTicks, roomsOf, askContext,
  tabWalkView, walkRefs, inProject, areasOff, areaKey, workspacesOn, AREA_PAGES, areaScope, scopeKeep, scopeRow, escapeStep, keyScope, fileClick, scopedFileQueue, TOUR_VERSION, settingsAreaOf, tourIndex, tourOffered, tourSteps, queueLiveKeys, queueView, dayQueue, workViewIn, flowPageFor, flowMode,
  focusIndex, liveDescribeAfter, homeChosen, homeListParts, homeQueue, homeView, openStream, mergePages, commandSearch, workViewWrites, focusStep,
  canTab, flowArm, flowSettings, prepRunner, themesAsker, flowEarlyKept, prioOn, prioRows, workViewGo, workViewsIn, dayPagesOnWork, ghFilterKept,
  FILES_PAGE, filesMoved, ASK_ARCHIVE_DAYS, roomKept, USAGE_FLUSH_MS, createUsageLog, usageArea, usageControl, usagePlace, infoPoint, pointOpen, pointViewOn, flowBucketsOn,
  roundDraftOf,
  pointBack, pointList, ghWalkAt, flowOpenKey, machineModel, restartStep, RESTART_SLOW_MS, lostRestart, helloReload, savableSettings,
} from './logic.js'
import { T, language, setControl, setLanguage } from './text.js'

const params = new URLSearchParams(window.location.search)
const MOCK = params.get('mock') === '1'
// ?theme=light|dark forces the mode for this load and is never saved (the website demo); theme.js does the same
const THEME_OVERRIDE = themeOverride(window.location.search)
// ?ws=<area or workspace id> opens the cockpit filtered to it, once, when the first state came
let wsWord = params.get('ws')

// ---------------------------------------------------------------- storage (per viewer, optional)

function load(key, fallback) {
  try {
    // a choice made while the cockpit was still the web dashboard (bridge-web.*) carries over once
    const v = window.localStorage.getItem(key) ?? window.localStorage.getItem(key.replace(/^bridge-cockpit\./, 'bridge-web.'))
    return v === null ? fallback : v
  } catch {
    return fallback
  }
}

/** Whether this load is the browser's reload of the page, not a new visit (a bookmark, a new tab) */
function reloaded() {
  try { return window.performance?.getEntriesByType?.('navigation')?.[0]?.type === 'reload' } catch { return false }
}

/** The news ticker's marks in this browser: the ids of the news opened, and since when a news item counts
 *  as new (the visit before this one; a reload is no new visit). A convenience, never state */
function loadTickerRead() {
  try {
    const v = JSON.parse(window.localStorage.getItem('bridge-cockpit.tickerRead') ?? '[]')
    return Array.isArray(v) ? v.filter(x => typeof x === 'string').slice(-300) : []
  } catch {
    return []
  }
}

function tickerSince() {
  const last = Number(load('bridge-cockpit.tickerVisit', 0)) || 0
  if (reloaded()) return Number(load('bridge-cockpit.tickerSince', 0)) || 0
  save('bridge-cockpit.tickerSince', String(last))
  save('bridge-cockpit.tickerVisit', String(Date.now()))
  return last
}

/** The live feed, kept in this browser so a reload does not empty it; a convenience, never state */
function loadFeed() {
  try {
    const v = JSON.parse(window.localStorage.getItem('bridge-cockpit.feed') ?? '[]')
    return Array.isArray(v) ? v.filter(e => e && typeof e.kind === 'string' && Number.isFinite(e.at)).slice(0, 50) : []
  } catch {
    return []
  }
}

function noteFeed(events) {
  if (!events.length) return
  store.set(s => ({ ...s, feed: addFeed(s.feed ?? [], events, 50) }))
  save('bridge-cockpit.feed', JSON.stringify(store.get().feed))
}

function save(key, value) {
  try {
    window.localStorage.setItem(key, value)
  } catch { /* storage blocked: the choice lasts for this page only */ }
}

/** The points due later that this browser took back on before their day (Work through, Not now: Back on), the ones
 *  whose day came dropped */
function loadEarly() {
  try {
    return flowEarlyKept(JSON.parse(load('bridge-cockpit.flowEarly', '{}')), isoDate(Date.now()))
  } catch {
    return {}
  }
}

/** The filters of the GitHub page kept in this browser, per section (round 6c); a convenience, never state */
function loadGhFilter() {
  try {
    return ghFilterKept(JSON.parse(load('bridge-cockpit.ghFilter', '{}')))
  } catch {
    return {}
  }
}

/** The room of the Chat this viewer had open last (round 6d C3, views/nav.js keeps it on every pick), marked as
 *  kept: one that is gone by now shows the chat (logic.js roomShown). A convenience, never state */
function lastRoom() {
  return roomKept(load('bridge-cockpit.chatRoom', null))
}

/** The fields of the Chat as this viewer left them (logic.js fieldsOf reads any value); a convenience, never state */
function lastFields() {
  try {
    return JSON.parse(load('bridge-cockpit.chatFields', 'null'))
  } catch {
    return null
  }
}

function lastLink() {
  try {
    const v = JSON.parse(load('bridge-cockpit.chatLink', '{}'))
    return { follow: v?.follow === true, jump: v?.jump === true }
  } catch {
    return { follow: false, jump: false }
  }
}

function lastPins() {
  try {
    const v = JSON.parse(load('bridge-cockpit.chatPins', '[]'))
    return Array.isArray(v) ? v.filter(x => typeof x === 'string').slice(0, 20) : []
  } catch {
    return []
  }
}

/** Cockpit follows the terminal: the tab that came to the front there comes up here, once per change, and never
 *  while you type in the page */
function followFront(before, after) {
  const { ui } = store.get()
  if (!ui.link?.follow || ui.page !== CHAT_PAGE) return
  const front = (after ?? []).find(x => x.front)
  if (!front || (before ?? []).find(x => x.front)?.ref === front.ref || ui.room?.id === front.ref) return
  if (document.activeElement?.closest?.('input, textarea, [contenteditable]')) return
  ctl.pickRoom({ kind: 'tab', id: front.ref })
}

/** The last question this viewer opened (round 6d), so a reload and the header's Ask find it again; a
 *  convenience, never state: a question the server no longer has opens a new one */
function lastAsk() {
  const v = load('bridge-cockpit.lastAsk', null)
  return typeof v === 'string' && /^q[0-9a-f]{10}$/.test(v) ? v : null
}

// ---------------------------------------------------------------- store

function createStore(initial) {
  let state = initial
  const subs = new Set()
  return {
    get: () => state,
    set(fn) {
      const next = typeof fn === 'function' ? fn(state) : { ...state, ...fn }
      if (next === state) return
      state = next
      for (const s of subs) s(state)
    },
    subscribe(fn) {
      subs.add(fn)
      return () => subs.delete(fn)
    },
  }
}

const store = createStore({
  boot: { status: 'loading', error: null, version: null, config: {}, scratch: null, warnings: [] },
  server: null, model: null, tabs: { at_ms: 0, tabs: [], error: null, control: null }, sessions: { at_ms: 0, sessions: [] },
  quick: { available: false, default: 'haiku', models: ['haiku', 'sonnet', 'opus'], convs: [] },
  agents: { peers: [], convs: [] },
  triage: { items: {}, last: null, running: null },
  // the describe view per key (describe.py state_for) as the server last said it, live: its `describe` event and the
  // answer of a describe action; the next model carries it on its rows, so a new model clears it (views/card.js)
  describe: {},
  // the themes of Work through (themes.py state): the themes, the theme of each point, the suggestions
  themes: null,
  // the read marks of Work through (seen.py state): {marks: {key: {at, m, until, unread}}, focus: [key]}
  seen: { marks: {}, focus: [] },
  history: [],
  jev: { enabled: false, ready: false, reason: 'off' },
  workers: { status: 'idle', data: null, error: null },
  usage: { status: 'idle', data: null, error: null, days: 7 },
  // the A2A traffic tab (views/a2a.js): GET /api/a2a/traffic for hours and peer, and one exchange when opened
  a2a: { status: 'idle', data: null, error: null, hours: 48, peer: '', exchange: null, log: null },   // days: the range the overview page asked for (7, 30, 90)
  // the Bridges page (views/bridges.js): GET /api/rounds, the shared counts (state.rounds) and the question being written,
  // which this browser keeps until its round is there
  bridges: { status: 'idle', data: null, error: null },
  rounds: null,
  // the page "Projects" (views/delegations.js): GET /api/delegations, and what every tab holds of it (state.delegations)
  projects: { status: 'idle', data: null, error: null },
  delegations: null,
  roundDraft: roundDraftOf(load('bridge-cockpit.roundDraft', null)),
  costs: { status: 'idle', data: null, error: null },   // the cloud costs per account (cloud-costs.py, read by bridge-resources.py costs)
  noise: { status: 'idle', data: null, error: null },   // the loud inbox sources and the mute rules (inbox.py stats)
  jevOrder: {},   // per page with `jev:`: { order, error, running }
  home: { tiles: null, seen: null, pins: [] },
  feed: loadFeed(),   // the live feed of the start page: what happened while the page was open (logic.js feedEvents)   // the start page's choice, what it offered, the pinned rows (server, state.json)
  loading: { pass: null }, relay: { enabled: false, online: false, reason: null, session: null, records: [] },
  cmux: { ok: true, error: null },
  driver: { caps: null },
  launch: null,        // the model an agent tab starts with (state.launch); null: an older server, the choice stays hidden
  ticker: null,        // the news ticker (state.ticker); null: an older server, the band and its settings stay hidden
  workspaces: null,    // the areas with their switches and rules (state.workspaces); null: an older server
  views: null,         // the pages and sections switched off on this machine (state.views); null: an older server
  guide: null,         // the decision guide of waiting tabs (state.guide); null: an older server, the guide stays hidden
  features: null,      // the feature switches beside the config and the presets (state.features); null: an older server
  terminal: null,      // the terminal drivers, this machine's choice, the one in effect (state.terminal); null: an older server
  tour: null,          // the first-run tour (state.tour): { enabled, done }; null: an older server, it never starts by itself
  work: null,          // the work tab as the config sets it (state.work): { view, focus_to_files }; null: an older server, as before
  rooms: null,         // the chat as cmux (state.rooms: layout, root, control, Bridges); null: an older server, the classic chat
  launchRoutes: {},    // per row key the recommendation of Auto: { title, status: loading|ok|error, route }   // null: not known yet, every button shows; a list: only what the terminal driver serves
  notes: [], toasts: [], toastsMore: 0, conn: 'connecting', connMs: Date.now(), now: Date.now(), mock: MOCK,
  layout: 'wide',
  ui: {
    // a new visit opens on the start page, a reload stays where it was; the project chip chosen there is kept
    // a deep link into the A2A traffic tab (?sel=in:<id>, ?view=log) opens that tab (views/a2a.js reads the rest)
    page: params.get('sel') || ['overview', 'log', 'health'].includes(params.get('view')) ? A2A_TRAFFIC_PAGE
      : params.get('page') === 'bridges' ? BRIDGES_PAGE     // ?page=bridges, with &round=<id> one round open
      : params.get('page') === 'data-rooms' ? DATA_ROOMS_PAGE
      : params.get('page') === 'delegations' ? DELEGATIONS_PAGE
      : reloaded() ? load('bridge-cockpit.page', START_PAGE) : START_PAGE, selectedKey: null,
    // the area Work, Chat and Sessions show (logic.js areaScope), Work's star filter, the news on the start page
    // one area filter: the project chosen on the start page before it was one carries over
    area: load('bridge-cockpit.area', '') || load('bridge-cockpit.homeProject', '') || null, pinnedOnly: load('bridge-cockpit.pinnedOnly', '0') === '1',
    tickerOnStart: load('bridge-cockpit.tickerOnStart', '0') === '1',
    roundOpen: /^r-[0-9a-f]{16}$/.test(params.get('round') ?? '') ? params.get('round') : null, roundPane: params.get('round') ? 'rounds' : 'ask', roundTests: false, roundFind: '', roundsEarlier: false,
    // Projects: tiles or flow, kept in this browser, and the part that is open ("tasks/<slug>/<part>")
    projectView: load('bridge-cockpit.projectView', 'tiles') === 'flow' ? 'flow' : 'tiles', projectPart: null,
    projectFinished: load('bridge-cockpit.projectFinished', 'closed') === 'open',
    // the form of that page: which one is open ('new' or the id of a session), and what was typed into each
    projectForm: null, projectDrafts: {}, projectMade: null,
    coreConv: null, coreBrief: false, focusKey: null, picked: [], expanded: {}, sent: [],
    // the view of the work tab (due, area, jev); a page with jev: outside it reads area and jev the same way
    workView: load('bridge-cockpit.workTab', 'due'),
    workKind: load('bridge-cockpit.workKind', null),
    theme: THEME_OVERRIDE ?? load('bridge-cockpit.theme', 'auto'), drawer: null, item: null, pane: 'day', confirm: null, askFallback: null, pageDetail: false, queue: null, focusAt: null,
    // where the files tab stands in its queue (views/dossier.js), held by the task key; filesWalk: the walk is on
    // (the tab starts on its search), with the words, the state (open, done, all) and the kind the start filters by
    dossierAt: null, filesWalk: false, filesQ: '', filesState: 'open', filesKind: null,
    // a file opened from the search beside that queue (its slug), and the suggested next step asked in one: { slug, conv }
    dossierOpen: null, suggest: null,
    // the Work through page (views/flow.js): where it stands in its queue (held by the card's id), the chip that
    // filters it, the jump to a tab the return card asks about ({key, ref, title, at, armed}, kept in memory only, so
    // a reload brings no old card back), the row Advise answered ({key, conv}) and how many it decided since load
    flowAt: null, flowChip: 'all', flowJump: null, flowAdvice: null, flowDecided: 0,
    // its left column: by themes or by areas (flowMode, kept in this browser), the theme or area entered in each
    // ({themes, areas}, null for the level of all), the overview of it or a point in the middle (flowView), the keys
    // ticked (one selection for the overview and Running now), a batch that ran ({n, undo, from}: the overview's, a
    // list's of Not now or the instruction line's) and a themes run of the page in flight. Round 4: Prio as a third
    // order, the entry of Running now open in the middle (flowView run, flowRunFrom the list it came from: the view
    // running of round 5 or the overview), the group of Not now open there (flowView left) with its own ticks, and the
    // points due later the viewer took back on before their day ({key: until}, kept in this browser, pruned once that
    // day came)
    flowMode: ['areas', 'prio'].find(v => v === load('bridge-cockpit.flowMode', 'themes')) ?? 'themes', flowSide: {},
    flowView: 'overview', flowPicked: [], flowBatch: null,
    flowThemesBusy: false, flowRunId: null, flowRunFrom: 'overview', flowLeft: null, flowLeftPicked: [], flowEarly: loadEarly(),
    // stage 1 of the one point view: a row of Not now open in the middle ({id, i}, held as the queue holds a point), a
    // point of its own ({key, file, from}: a row that stands nowhere on the page), Instruct or Ask under the card and the
    // question asked there ({key, conv})
    flowLeftAt: null, flowSolo: null, flowLine: 'instruct', flowAsk: null,
    // Work through by the briefing's buckets (cockpit.flow.buckets, views/flowbuckets.js): the bucket open and the
    // point in front, held by its id so the next one moves up after an answer
    flowBucket: null, flowBucketAt: null, flowAnswered: {},
    // stage 2: a finished AI run of Finished, to read open in the middle ({id, i}), null for the list
    flowReadAt: null,
    // stage 3: the list a way to the point in front came from ({items, i, back}, logic.js pointList): the walk walks it,
    // To the list leads back to where it stood; every other way inside Work through lets it go
    flowList: null,
    // round 3: the tab under the card of an open point (it stays from point to point, kept in this browser), the
    // filter of its Activity, and the plan the instruction line made of a sentence, waiting for Run
    flowTab: ['desc', 'steps', 'activity', 'related'].find(v => v === load('bridge-cockpit.flowTab', 'desc')) ?? 'desc',
    flowFilter: 'all', flowPlan: null,
    // the GitHub page (views/github.js, round 6c): the filter bar's choice per section and whether the rows stand
    // under their board, both kept in this browser
    ghFilter: loadGhFilter(), ghGroup: load('bridge-cockpit.ghGroup', 'on') !== 'off',
    settingsSection: load('bridge-cockpit.settingsSection', 'setup'),   // Setup first, where the view carries it (settings.js)
    busy: {}, snapshotText: null, openMsg: null, tabView: null, room: lastRoom(), quickConv: lastAsk(), asksAll: false, agentPeer: null, agentConv: null, agentMode: 'question', agentsListHidden: load('bridge-cockpit.agentsList', 'shown') === 'hidden',
    // the area the Chat as cmux shows, its work or the A2A agents (views/nav.js chatAreaOf); kept in this browser
    chatArea: load('bridge-cockpit.chatArea', 'work') === 'a2a' ? 'a2a' : 'work',
    railHidden: load('bridge-cockpit.rail', 'shown') === 'hidden',
    // keyboard shortcuts wait until switched on in the settings (this browser only): a stray letter acts on nothing
    shortcuts: load('bridge-cockpit.shortcuts', 'off') === 'on',
    // the order of the workspaces in the chat as cmux: the terminal's (default) or the most urgent first; kept in this browser
    roomsSort: ['urgency', 'status'].find(v => v === load('bridge-cockpit.roomsSort', 'terminal')) ?? 'terminal',
    fields: lastFields(), fieldsFull: false, pins: lastPins(), bells: {}, chatFind: '', newChat: null, link: lastLink(),
    answered: {},   // per tab ref the answer the page sent last: { hash, q, ms } (views/reply.js)
    renaming: null,  // the tab or workspace whose name is being typed: { kind: 'tab' | 'ws', id: ref } (views/rooms.js)
    // organize with AI (views/organize.js): { busy, applying, proposal, ticks: { id: true }, result } while open
    organize: null,
    // the first-run tour (views/tour.js): { step, from } while it runs, from: the page to go back to
    tour: null,
    hints: false,   // the explain overlay (views/hints.js): notes over the page, open or not
    tickerPaused: load('bridge-cockpit.tickerPaused', '0') === '1', tickerRead: loadTickerRead(), tickerSince: tickerSince(), quickModel: load('bridge-cockpit.quickModel', null),
    launchModel: load('bridge-cockpit.launchModel', null), launchEffort: load('bridge-cockpit.launchEffort', null), rvFilter: 'all', rvSort: 'verdict', rvPicked: [],
  },
  // the facts read on demand: an inbox item, a task's file, the Activity of a point of Work through (by row key)
  details: { inbox: {}, task: {}, activity: {} },
  more: {},
  // the search of the files view (/api/find): { q, status: loading|ok|error|tooShort, data, error }; null: none
  find: null,
  // the records of the files tab's start (/api/records): { status: loading|ok|error, data, error, at }; null: not read
  records: null,
  // the files tab's question to the AI (verb files_ask): { status: loading|ok|error, data, error }; null: none asked
  filesAsk: null,
  // a page's search over every day before (/api/timeline): { q, status: loading|ok|error, data, error }; null: none
  timeline: null,
  // its question to the AI (verb timeline_ask): { status: loading|ok|error, data, error }; null: none asked
  timelineAsk: null,
  // a log page's time range (/api/logrange): { from, to (the days asked, from null for the whole log), status, data, error }
  logRange: null,
  // the history beside the log for Every day's chart (/api/logrange?sources=other): { q, status, data, error }
  logEvents: null,
  // the text of the range's rows the list drew, by id, for one answer: { rev, texts: {id: text} }
  logText: null,
  // the ids of the range's rows that hold the typed words: { q, rev, status, ids }
  logHits: null,
  // the questions archived in the last days (/api/chats/archive), read once "all" is asked for: { status, convs }
  chatArchive: null,
})

// a question opened is kept as the last one; a new chat keeps the one before for the next reload
let keptAsk = store.get().ui.quickConv
store.subscribe(s => {
  const id = s.ui.quickConv
  if (id && id !== keptAsk) { keptAsk = id; save('bridge-cockpit.lastAsk', id) }
})

const setUi = patch => store.set(s => ({ ...s, ui: { ...s.ui, ...(typeof patch === 'function' ? patch(s.ui) : patch) } }))

let api = null
let toastSeq = 0
let peekFrom = null      // the title a side detail was opened from: focus goes back there on close

// ---------------------------------------------------------------- notes and toasts

function pushNote(note, { toast = true, linger = 6000 } = {}) {
  if (!note || !note.text) return
  const now = Date.now()
  store.set(s => {
    const next = pushNoteState(s, { ...note, at: note.at ?? clock(now) }, now, toastSeq + 1, toast)
    if (next.dup) {
      // a toast of the same text is still up: the twin gives it what it lacks and keeps it up as long as its
      // own would stay (logic.js giveTwin)
      const twin = giveTwin(s.toasts, note)
      if (!twin) return s
      toastTimers.start(twin.id, toastLinger(s.toasts.find(t => t.id === twin.id).tone, linger))
      return { ...s, toasts: twin.toasts }
    }
    if (next.toast) {
      toastSeq = next.toast.id
      toastTimers.start(next.toast.id, toastLinger(next.toast.tone, linger))
    }
    // a toast pushed out stops its timer: it is gone from the screen and counted in toastsMore
    for (const id of next.out) toastTimers.stop(id)
    return { ...s, notes: next.notes, toasts: next.toasts, toastsMore: next.toastsMore }
  })
}

function dismissToast(id) {
  toastTimers.stop(id)
  store.set(s => ({ ...s, ...dismissState(s, id) }))
}

// a toast waits while the pointer or the focus is inside it, a bad one until it is dismissed (logic.js)
const toastTimers = createToastTimers({ expire: dismissToast })

function clock(ms) {
  const d = new Date(ms)
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

const failNote = createFailNote(
  () => store.set(s => ({ ...s, boot: { ...s.boot, status: 'unauthorized' } })),
  res => pushNote({ text: errorText(res.error, T()), tone: 'bad' }))

// ---------------------------------------------------------------- theme and layout

const darkQuery = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null

function applyTheme(mode) {
  const dark = mode === 'dark' || (mode === 'auto' && !!darkQuery?.matches)
  const root = document.documentElement
  root.classList.toggle('dark', dark)
  root.classList.toggle('light', !dark)
  root.setAttribute('data-theme-mode', mode)
}

darkQuery?.addEventListener?.('change', () => applyTheme(store.get().ui.theme))

const wideQuery = window.matchMedia('(min-width: 1280px)')
const mediumQuery = window.matchMedia('(min-width: 900px)')

function updateLayout() {
  const layout = wideQuery.matches ? 'wide' : mediumQuery.matches ? 'medium' : 'narrow'
  store.set(s => (s.layout === layout ? s : { ...s, layout, ui: { ...s.ui, drawer: layout === 'wide' && s.ui.drawer === 'tabs' ? null : s.ui.drawer } }))
}
wideQuery.addEventListener('change', updateLayout)
mediumQuery.addEventListener('change', updateLayout)

// ---------------------------------------------------------------- live events

// whether a page view was left with the model at hand: the first one waits for it, since the remembered view
// and the start view read it (pageSeen, applyState)
let bootSeen = false

function applyState(payload) {
  store.set(s => ({
    ...s,
    server: payload.server ?? s.server,
    // what this machine switched off leaves the model at once (Settings, On this machine)
    model: machineModel(payload.model ?? null, payload.views ?? s.views),
    more: freshMore(s.more, payload.model ?? null),
    tabs: payload.tabs ?? s.tabs,
    sessions: payload.sessions ?? s.sessions,
    quick: payload.quick ?? s.quick,
    personAsk: payload.person_ask ?? s.personAsk,
    agents: payload.agents ?? s.agents,
    rounds: payload.rounds ?? s.rounds,
    delegations: payload.delegations ?? s.delegations,
    triage: payload.triage ?? s.triage,
    jev: payload.jev ?? s.jev,
    // Prio's second ranker: whether Haiku can read in, its runs left today, the fallback (prio.py)
    prio: payload.prio ?? s.prio,
    loading: payload.loading ?? s.loading,
    relay: payload.relay ?? s.relay,
    cmux: payload.cmux ?? s.cmux,
    driver: payload.driver ?? s.driver,
    home: payload.home ?? s.home,
    launch: payload.launch ?? s.launch,
    ticker: payload.ticker ?? s.ticker,
    guide: payload.guide ?? s.guide,
    features: payload.features ?? s.features,
    terminal: payload.terminal ?? s.terminal,
    workspaces: payload.workspaces ?? s.workspaces,
    views: payload.views ?? s.views,
    tour: payload.tour ?? s.tour,
    work: payload.work ?? s.work,
    themes: payload.themes ?? s.themes,
    // the read marks of Work through (cockpit.flow.seen, seen.py)
    seen: payload.seen ?? s.seen,
    // what the day's budgets of Work through still hold: summaries and instructions (round 3)
    flow_ai: payload.flow_ai ?? s.flow_ai,
    rooms: payload.rooms ?? s.rooms,
    // a note keeps its date for the history's days (server at_ms); one of an older server has none (0)
    notes: Array.isArray(payload.notes) ? payload.notes.slice(-20).map(n => ({ ...n, ms: n.at_ms ?? 0 })) : s.notes,
  }))
  // the answers being written, whole: a page that connects in the middle of one shows all of it
  if (payload.quick_live) quickLive.set(quickLiveSnapshot(payload.quick_live))
  // the config's view first: a remembered check that moved onto a page then opens in By source (fixPage)
  workDefault()
  fixPage()
  offerTour()
  if (!bootSeen && payload.model) pageSeen(store.get().ui.page)
  if (!workspacesOn(store.get()) && store.get().ui.area) ctl.setArea(null)
  if (wsWord) {
    const area = workspacesOn(store.get()) ? areaOfWord(store.get(), wsWord) : null
    wsWord = null
    if (area) ctl.setArea(area)
  }
}

let workOffer = true   // a visit takes the work tab's view from the config once, on its first state with one
let filesTyping = null   // the files tab's search asks the server once typing rests (ctl.setFilesFilter)
const logTextAsked = new Set()   // rev:id of the log rows whose text is asked for already (ctl.loadLogText)

/** The view the work tab opens on, from cockpit.work_view: a config changed since this browser saw it wins once
 *  over the remembered click, after that the click holds (logic.js workViewStart) */
function workDefault() {
  const s = store.get()
  if (!workOffer || !s.work) return
  workOffer = false
  const stored = { workTab: load('bridge-cockpit.workTab', null), workTabSeen: load('bridge-cockpit.workTabSeen', null) }
  const { view, writes } = workViewWrites(stored, s.work?.view)
  for (const [k, v] of Object.entries(writes)) save(`bridge-cockpit.${k}`, v)
  if (view !== s.ui.workView) setUi({ workView: view })
}

let tourOffer = true   // a visit offers the tour once, on its first state; Help and Settings start it again

/** The first-run tour on a first visit: the server says it never ended and the config leaves it on */
function offerTour() {
  const s = store.get()
  if (!tourOffer || !s.tour) return
  tourOffer = false
  if (tourOffered(s.tour) && !s.ui.tour) setUi({ tour: { id: 'welcome', from: s.ui.page } })
}

/** A stored page that the profile no longer has falls back to the Briefing ('@check' is the page's own); a sub page
 *  has no tab but is a page all the same (parentOf) */
function fixPage() {
  const s = store.get()
  // the files as a view of the work tab, remembered by this browser or named by the config: a tab of their own since
  // round 6c; the work tab keeps the view it falls back to, a visit on it lands on the files tab once
  const moved = s.model ? filesMoved(s) : null
  if (moved) {
    save('bridge-cockpit.workTab', moved.view)
    setUi({ workView: moved.view })
    if (moved.page) ctl.setPage(moved.page)
  } else if (s.model && s.ui.page === CHECK_PAGE && !pageOrder(s).includes(CHECK_PAGE)) ctl.openReview()   // the check moved onto a page
  else if (s.ui.page === AGENTS_PAGE && agentsInChat(s)) ctl.setPage(AGENTS_PAGE)   // as cmux without a Bridges page the agents live in the Chat
  // the page @flow of an older cockpit: the work tab in its view; a Sessions page stored before round 6, where Running
  // now lists the sessions: Running now (meant for one release; after it the fallback below opens Today)
  else if (flowPageFor(s.ui.page, s)) ctl.setPage(s.ui.page)
  else if (s.model && !pageOrder(s).includes(s.ui.page) && !parentOf(s, s.ui.page) && s.ui.page !== 'briefing' && s.ui.page !== CHAT_PAGE && !(s.ui.page === JEV_PAGE && s.jev?.enabled)) setUi({ page: workTabOn(s) ? 'briefing' : START_PAGE })
}

// the code this page runs, as the first hello named it (server.py web_stamp); a later other one is newer code
let pageCode = null
let lastInput = 0
const editing = () => {
  const a = document.activeElement
  return !!a && (a.isContentEditable || (/^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName) && String(a.value ?? '').trim() !== ''))
}
/** Load the newer code once nobody types (logic.js reloadSafe): looked at again every few seconds until then, and
 *  only while newer code waits */
function reloadWhenSafe() {
  if (!lastInput) {
    lastInput = Date.now()
    for (const ev of ['keydown', 'pointerdown', 'input']) window.addEventListener(ev, () => { lastInput = Date.now() }, { capture: true, passive: true })
  }
  if (reloadSafe({ hidden: document.hidden, editing: editing(), idleMs: Date.now() - lastInput })) { window.location.reload(); return }
  setTimeout(reloadWhenSafe, 5000)
}

const handlers = {
  hello(p) {
    // a save of Settings, Features restarted the server: it is back, the page loads anew with what it now serves
    if (featuresRestart({ kind: 'hello' })) { window.location.reload(); return }
    // the server started again while a restart waited or was asked for, from another tab or by hand: this tab loads
    // anew too, once nobody types, since a config feature such as the chat layout shapes the page (logic.js helloReload)
    const started = Number.isFinite(p?.started_ms) ? p.started_ms : null
    const again = helloReload(serverStarted, started, store.get().features?.restart)
    if (started != null) serverStarted = started
    if (again && !restartReload) { restartReload = true; reloadWhenSafe() }
    const seen = codeSeen(pageCode, p?.code)
    pageCode = seen.code
    if (seen.newer && !store.get().ui.newCode) {
      setUi({ newCode: true })
      reloadWhenSafe()
    }
    if (p?.language && p.language !== language()) {
      setLanguage(p.language)
      document.documentElement.lang = language()
      store.set(s => ({ ...s }))
    }
  },
  state: applyState,
  view(model) {
    // what this machine switched off leaves the model at once (Settings, On this machine)
    model = machineModel(model, store.get().views)
    // the return channel: an answer that was not there before is worth a note
    const had = new Map((store.get().model?.returns ?? []).map(r => [r.key, r.stage]))
    for (const r of model?.returns ?? []) {
      if (had.size && had.has(r.key) && !['result', 'done'].includes(had.get(r.key)) && ['result', 'done'].includes(r.stage)) {
        pushNote({ text: T().home.returnArrived(r.title), tone: 'ok', go: { kind: 'row', key: r.key } }, { linger: 12000 })
      }
    }
    const prev = store.get()
    noteFeed(feedEvents(prev.model, model, prev.tabs?.tabs, prev.tabs?.tabs, Date.now()))
    store.set(s => ({ ...s, model, describe: liveDescribeAfter(s.describe, model), more: freshMore(s.more, model) }))
    // the jobs on Start (station, status) were read once at load: a new pass may bring their new view
    if (workersDue(prev.model, model, prev.workers)) ctl.loadWorkers()
    fixPage()
  },
  // only the pages that changed (review C34): put in by id and handled as a whole view; one that cannot be
  // put in (an older seq, an unknown page) asks for the whole state once
  view_pages(ev) {
    const model = mergePages(store.get().model, ev)
    if (model) return handlers.view(model)
    if ((store.get().model?.seq ?? 0) < (ev?.seq ?? 0)) api.state().then(st => (st.ok ? applyState(st.data) : failNote(st)))
  },
  tabs(tabs) {
    const prev = store.get()
    if (prev.model) noteFeed(feedEvents(prev.model, prev.model, prev.tabs?.tabs, tabs?.tabs, Date.now()))
    store.set(s => ({ ...s, tabs, ui: { ...s.ui, answered: pruneAnswered(s.ui.answered, Date.now()) } }))
    followFront(prev.tabs?.tabs, tabs?.tabs)
    for (const ref of Object.keys(prev.ui.bells ?? {})) {
      const was = prev.tabs?.tabs?.find(x => x.ref === ref), now = tabs?.tabs?.find(x => x.ref === ref)
      if (was?.state === 'working' && now && now.state !== 'working') {
        ctl.toggleBell(ref)
        pushNote({ text: T().tools.doneNote(now.name), at: Date.now() }, { toast: true })
      }
    }
  },
  quick(q) {
    const before = store.get().quick?.convs ?? []
    store.set(s => ({ ...s, quick: q }))
    // an answer that comes while the chat is not in view says so, with the way back to it
    const ui = store.get().ui
    const inView = ui.tabView === '@ask' || (ui.page === CHAT_PAGE && !ui.tabView)
    for (const c of q?.convs ?? []) {
      const was = before.find(b => b.id === c.id)
      const last = c.turns?.[c.turns.length - 1]
      // a suggested next step shows in its file, never as a chat answer
      if (was?.running && !c.running && last?.a && c.place !== 'suggest' && !(inView && ui.quickConv === c.id)
        // nor one that stands open in its point of a check-off block (views/checkoff.js)
        && !document.querySelector(`.co-chat[data-conv="${c.id}"]`)) answeredNote(last.q, { kind: 'ask', id: c.id })
    }
  },
  triage(tr) {
    store.set(s => ({ ...s, triage: tr }))
  },
  // the themes of Work through changed: a run, a move, a new name (themes.py changed)
  themes(ev) {
    if (ev && typeof ev === 'object') store.set(s => ({ ...s, themes: ev }))
  },
  // a read mark changed: a point opened, marked unread, put to a revisit day, kept in focus, here or in another browser
  seen(ev) {
    if (ev && typeof ev === 'object' && ev.marks) store.set(s => ({ ...s, seen: ev }))
  },
  // a brief written, proposed, applied or dropped, here or by the server's own pass (describe.py changed)
  describe(ev) {
    if (typeof ev?.key === 'string') store.set(s => ({ ...s, describe: { ...s.describe, [ev.key]: ev } }))
  },
  // the A2A journal changed through the cockpit (a follow up read a task again): the tab reads it again
  a2a() {
    const a2a = store.get().a2a
    if (!a2a?.data) return
    ctl.loadA2A({ hours: a2a.hours, peer: a2a.peer })
    if (a2a.exchange?.id) ctl.openA2AExchange(a2a.exchange.id, a2a.exchange.direction ?? '')
    if (a2a.log?.filters) ctl.loadA2ALog(a2a.log.filters)
  },
  agents(a) {
    const before = store.get().agents?.convs ?? []
    store.set(s => ({ ...s, agents: a }))
    // an agent that answers while its conversation is not in view says so, with the way to it
    const ui = store.get().ui
    for (const c of a?.convs ?? []) {
      const was = before.find(b => b.id === c.id)
      const last = c.turns?.[c.turns.length - 1]
      const page = agentsLanding(store.get())
      const inView = ui.page === page.page && (!page.chatArea || ui.chatArea === page.chatArea) && !ui.tabView && ui.agentConv === c.id
      if (was?.running && !c.running && (last?.a || last?.waiting) && !inView) {
        pushNote({ text: T().agentAnswered(c.peer, last.waiting), tone: last.waiting ? 'info' : 'ok', go: { kind: 'conv', id: c.id } }, { linger: 20000 })
      }
    }
  },
  // the answer while it is written: the new piece of its text and what it reads; null when the turn is
  // over. It goes to its own small store, so only the chat re-renders, not the page (views/chat.js)
  person_ask(p) {
    store.set(s => ({ ...s, personAsk: p }))
  },
  quick_live(p) {
    quickLive.set(applyQuickLive(quickLive.get(), p))
  },
  sessions(sessions) {
    store.set(s => ({ ...s, sessions }))
  },
  loading(loading) {
    store.set(s => ({ ...s, loading }))
  },
  // the server says each action in a note to every page; the steps of a batch of Work through land in the notes
  // only, since the batch says itself in one toast with one undo (ctl.flowBatch, quietNotesUntil)
  note(n) {
    pushNote(n, { toast: Date.now() > quietNotesUntil })
  },
  relay(record) {
    const before = (store.get().relay?.records ?? []).find(r => r.id === record?.id)
    store.set(s => ({ ...s, relay: { ...s.relay, records: upsertRecord(s.relay.records, record) } }))
    // an answer that arrives while the Claude window is closed says so, with the way to it
    if (record?.status === 'answered' && before?.status !== 'answered' && store.get().ui.tabView !== '@control') {
      answeredNote(record.preview, { kind: 'claude' })
    }
  },
  // the model choice changed (a save here or in another browser): the new block, the old recommendations go
  launch(l) {
    clearRoutes(l)
  },
  // the news ticker changed: new items, a refresh or an edit ended, settings saved here or in another browser
  ticker(tk) {
    store.set(s => (newerTicker(s.ticker, tk) ? { ...s, ticker: tk } : s))
  },
  // a switch or a workspace's file changed, here or in another browser
  workspaces(w) {
    workspacesAnswer({ workspaces: w })
  },
  // a page or a section switched on or off on this machine, here or in another browser, or a new list of them
  views(v) {
    viewsAnswer({ views: v })
  },
  // a feature switch or a preset changed, here, in another browser or by a reset (state.features, features.py)
  features(f) {
    if (f && typeof f === 'object') store.set(s => ({ ...s, features: f }))
  },
  // this machine's terminal driver changed, here or in another browser (state.terminal, workplace.py driver)
  terminal(t) {
    if (t && typeof t === 'object') store.set(s => ({ ...s, terminal: t }))
  },
  // the decision guide changed: a reading started or ended, a tab left, the switches changed here or elsewhere
  guide(g) {
    store.set(s => (newerTicker(s.guide, g) ? { ...s, guide: g } : s))
  },
  // the first-run tour ended or was offered again, in this or another browser
  tour(tr) {
    // ended in another tab of this page: the offer open here closes too, the page goes back where it began
    const s = store.get()
    if (tr?.done && !s.tour?.done && s.ui.tour) ctl.tourClose()
    store.set(x => ({ ...x, tour: tr ?? x.tour }))
  },
  // a finding marked seen or shown again, here, in another browser or by an inbox item closed for a job: the
  // page rows come with the next model, the jobs with the workers view read again
  acks() {
    if (store.get().workers.data) ctl.loadWorkers()
  },
  // the start page's choice of tiles, made in this or another browser
  home(h) {
    store.set(s => ({ ...s, home: h ?? s.home }))
  },
  // a round changed, here, in another tab or in a terminal: the counts at once, the page reads the rest (views/bridges.js)
  rounds(r) {
    store.set(s => ({ ...s, rounds: r ?? s.rounds }))
  },
  // something on the page "Projects" changed: the tab's count at once, the open page reads the rest
  delegations(d) {
    store.set(s => ({ ...s, delegations: d ?? s.delegations }))
  },
  relay_state(rs) {
    store.set(s => ({ ...s, relay: { ...s.relay, ...rs, records: s.relay.records } }))
  },
  // a tab that starts waiting toasts while it is out of sight, else it says so in the history only; one past the
  // hour always toasts (logic.js alertToasts)
  alert(a) {
    const t = T()
    const text = a.kind === 'tab_long' ? t.tabLongToast(a.name) : t.tabToast(a.name, t.state[a.state] ?? a.state)
    pushNote({ text, tone: 'warn', go: { kind: 'tab', ref: a.ref } }, { toast: alertToasts(store.get(), a) })
    if (a.kind === 'tab_waiting' && store.get().boot.config?.voice) {
      try {
        const u = new SpeechSynthesisUtterance(t.voiceWaiting(a.name))
        u.lang = language()
        window.speechSynthesis.speak(u)
      } catch { /* no speech in this browser */ }
    }
  },
}

let probeTimer = null

/** "Claude answered to «...»" with the way to the answer (`go`); the question without its [web:...] tag, cut at 60 */
function answeredNote(q, go) {
  const x = String(q ?? '').replace(/^\[web:[^\]]*\]\s*/, '')
  pushNote({ text: T().claudeAnswered(x.length > 60 ? `${x.slice(0, 60)}…` : x), tone: 'ok', go }, { linger: 20000 })
}
let graceTimer = null
function onConn(conn) {
  // A reconnect attempt after a loss stays 'down' until the stream is open again: no flicker.
  store.set(s => {
    const next = conn === 'connecting' && s.conn === 'down' ? 'down' : conn
    return s.conn === next ? s : { ...s, conn: next, connMs: Date.now(), now: Date.now() }
  })
  clearTimeout(graceTimer)
  // back: a toast that says the server does not answer is no longer true
  if (conn === 'open') {
    const left = backOnline(store.get().toasts, T())
    for (const x of store.get().toasts) if (!left.includes(x)) toastTimers.stop(x.id)
    if (left.length !== store.get().toasts.length) store.set(s => ({ ...s, toasts: backOnline(s.toasts, T()) }))
  }
  // the warning shows once the stream has not been open for CONN_GRACE_MS: re-render then
  if (conn !== 'open') graceTimer = setTimeout(() => store.set(s => ({ ...s, now: Date.now() })), CONN_GRACE_MS + 100)
  if (conn === 'down' && !probeTimer) {
    // the stream was refused: a restarted server has a new token, then the page needs the new link
    probeTimer = setTimeout(async () => {
      probeTimer = null
      const res = await api.bootstrap()
      if (res.status === 401) store.set(s => ({ ...s, boot: { ...s.boot, status: 'unauthorized' } }))
      else if (res.ok) api.setCsrf(res.data.csrf)
    }, 1500)
  }
}

// ---------------------------------------------------------------- controller

function rowIndex() {
  return indexRows(store.get().model)
}

// while a batch of Work through runs, and a moment after its last step (the server's note of a step may come after
// its answer), the server's notes make no toast (handlers.note)
let quietNotesUntil = 0
const BATCH_NOTE_GRACE_MS = 2000

// the themes of Work through asked for by the page itself (logic.js themesAsker): each key once per page load, one run
// at a time, quietly (a refusal, the day's budget spent, says itself in the state the left column reads); a run that
// failed leaves its keys free for a later ask. No timer, only the view showing new points asks
const themesAuto = themesAsker(async keys => {
  if (store.get().ui.flowThemesBusy) return false
  setUi({ flowThemesBusy: true })
  try {
    const res = await api.action('flow_themes_run', { mode: 'assign', keys })
    if (res.ok && res.data?.themes) store.set(s => ({ ...s, themes: res.data.themes }))
    return !!res.ok
  } finally {
    setUi({ flowThemesBusy: false })
  }
})

// a quick question names the key of the chat's button only where the page has its shortcuts on (quick.py system_text)
const quickKeys = ui => (ui?.shortcuts ? { keys: true } : {})

// the refusal of an action, by the args object it was sent with, for reply() to show where it was asked
// (logic.js replyRefusal: a step that failed keeps its own note)
const refusals = new WeakMap()

async function act(verb, args = {}, opts = {}) {
  // a bulk leaves out the rows already in flight and says so, and marks each of the others busy (logic.js planBusy)
  const p = planBusy(verb, args, store.get().ui.busy)
  if (p.skipped.length) pushNote({ text: T().busySkipped(p.skipped.length), tone: 'warn' })
  if (p.refused) return null
  return withBusy(p.key, verb, async () => {
    // a start carries the chosen model and effort, only while launch is on (logic.js withLaunch)
    const st = store.get()
    const res = await api.action(verb, withLaunch(verb, p.args, st.launch, st.ui, st.launchRoutes))
    if (!res.ok) {
      // a refusal after a step that wrote (a row filed and hidden, then the start refused) still offers its undo
      // a page that says in its own place what became of its answer (`here`, views/delegations.js) shows both there
      if (res.data?.undo?.length) {
        if (!opts.here) pushNote({ text: errorText(res.error, T()), tone: 'bad', action: 'undo', undo: res.data.undo }, { linger: 10000 })
      } else if (res.status === 401) failNote(res)
      else if (!opts.own) pushNote(actionFailNote(res, T()))      // `own`: the page says why in its place
      if (res.error) refusals.set(args, replyRefusal(res))
      // another browser answered the point meanwhile: the page fetches it as it is now, so it never answers it twice
      if (res.error?.code === 'point_moved') api.state().then(st => (st.ok ? applyState(st.data) : null))
      return null
    }
    const r = res.data
    if (r.confirm) return r
    // a close, drop or hide can be taken back for a few seconds right here, and later from the history
    // a batch of the list says what it did once, with one undo for all (ctl.flowBatch): its steps stay quiet
    if (opts.quiet && r.ok) {
      if (store.get().ui.drawer === 'history') ctl.loadHistory()
    } else if (r.undo?.length && r.ok) {
      pushNote({ text: r.note || T().undoDone, tone: 'ok', go: r.go, action: 'undo', undo: r.undo }, { linger: 10000 })
      if (store.get().ui.drawer === 'history') ctl.loadHistory()
    } else if (r.note) pushNote({ text: r.note, tone: r.ok ? 'ok' : 'bad', go: r.go })
    // a themes verb answers with the themes as they are now
    if (r.themes) store.set(s => ({ ...s, themes: r.themes }))
    if (r.relay) store.set(s => ({ ...s, relay: { ...s.relay, records: upsertRecord(s.relay.records, r.relay) } }))
    // a describe action answers with the item's describe view: the card shows it before the next model comes
    if (r.describe && p.args.key) store.set(s => ({ ...s, describe: { ...s.describe, [p.args.key]: { key: p.args.key, ...r.describe } } }))
    // the task facts and inbox events of the touched row changed on disk: fetch them again when shown
    const touched = (p.args.key ? [p.args.key] : p.args.keys ?? []).map(k => rowIndex().get(k)).filter(Boolean)
    if (touched.length) store.set(s => ({ ...s, details: touched.reduce(invalidateDetails, s.details) }))
    if (r.settled?.length) {
      setUi(ui => ({ picked: ui.picked.filter(k => !r.settled.includes(k)), rvPicked: ui.rvPicked.filter(k => !r.settled.includes(k)),
        flowPicked: (ui.flowPicked ?? []).filter(k => !r.settled.includes(k)) }))
      // a row that left the list takes its open detail along: back to the list, whatever closed it
      const sel = store.get().ui.selectedKey
      if (sel && r.settled.includes(sel)) {
        if (store.get().ui.pageDetail) ctl.closePeek()
        else setUi({ selectedKey: null, pane: 'day' })
      }
    }
    return r
  }, { rows: p.rows, refuse: p.refuse })
}

/** An answer to a tab (views/reply.js): act(), and a refusal comes back as { refused, error } as well, so
 *  the reply shows it beside the field and keeps what was typed */
async function reply(verb, args, opts) {
  const sent = { ...args }
  const r = await act(verb, sent, opts)
  return r ?? refusals.get(sent) ?? null
}

/** Mark `key` busy while fn runs, and clear it however fn ends; a row action already busy runs nothing and says so (logic.js) */
const withBusy = createWithBusy(() => store.get().ui.busy, f => setUi(ui => ({ busy: f(ui.busy) })), () => pushNote({ text: T().busyAlready, tone: 'warn' }))

// the api is made at boot, after this line runs, so the loaders reach it through a forwarder
const loaders = createLoaders({ api: { get: p => api.get(p), post: (p, b) => api.post(p, b) }, set: store.set, fail: failNote, withBusy })

/** A question to Claude: a short session of its own (Haiku unless picked), shown in the question window.
 *  A free question in the window goes on in the open conversation; anything else starts a new one */
async function ask(kind, args = {}) {
  const ui = store.get().ui
  return withBusy(`ask:${kind}`, kind, async () => {
    const onChat = ui.page === CHAT_PAGE && !ui.tabView
    // one kept from before a reload that the server has archived since is no conversation to go on in
    const known = (store.get().quick?.convs ?? []).some(x => x.id === ui.quickConv)
    const conv = kind === 'free' && (ui.tabView === '@ask' || onChat) && known ? ui.quickConv : null
    // a free question carries what the page shows right now, as data beside it (the core asks without it)
    const context = kind === 'free' ? askContext(store.get(), language()) : ''
    const res = await api.ask(kind, context ? { ...args, context } : args, { via: 'quick', model: ui.quickModel, ...(conv ? { conv } : {}), ...quickKeys(ui) })
    if (res.ok && res.data?.conv) {
      // asked on the Chat tab it stays there, from anywhere else the chat window opens on it
      setUi(onChat && kind === 'free' ? { quickConv: res.data.conv } : { tabView: '@ask', quickConv: res.data.conv, openMsg: null })
      return true
    }
    failNote(res)
    return false
  })
}

/** A message to the control session itself, through the relay (its own window, "View" on its card) */
async function askControl(kind, args = {}, localText = '') {
  return withBusy(`ask:${kind}`, kind, async () => {
    const res = await api.ask(kind, args, { via: 'control' })
    if (res.ok && res.data?.record) {
      store.set(s => ({ ...s, relay: { ...s.relay, records: upsertRecord(s.relay.records, res.data.record) }, ui: { ...s.ui, askFallback: null } }))
      pushNote({ text: T().askQueued, tone: 'ok' }, { toast: true })
      // the answer comes in the control session: show it there at once, live, with room to reply
      setUi({ tabView: '@control', openMsg: null })
      return true
    }
    if (res.status === 409 && res.error?.code === 'relay_offline') {
      const record = res.data?.record ?? null
      setUi({ tabView: '@control', askFallback: { record, fallback: res.data?.fallback ?? { available: false, tab: null }, text: localText || record?.preview || '' } })
      pushNote({ text: T().errors.relay_offline, tone: 'warn' })
      return false
    }
    failNote(res)
    return false
  })
}

async function copy(text) {
  try {
    await navigator.clipboard.writeText(text)
    pushNote({ text: T().askCopied, tone: 'ok' })
    return true
  } catch {
    pushNote({ text: T().askCopyFailed, tone: 'warn' })
    return false
  }
}

/** The files view's measure: which page, and which view of it, was opened (POST /api/seen, one page_view line
 *  in the server's audit log). Nothing waits for the answer; an older server without the endpoint says 404 */
function pageSeen(page) {
  const s = store.get()
  // a page measured with the model at hand counts as the first one: applyState leaves none after it (fixPage)
  if (s.model) bootSeen = true
  const view = page === 'briefing' ? workViewIn(s)
    : page === START_PAGE ? homeView(homeChosen(s.model, s.home)) : null
  api.seen(page, view)
}

async function loadDetail(kind, id, fresh = false) {
  // `ver` ties the entry to the collect run it was read for; the old data stays visible meanwhile
  const ver = store.get().model?.collected_ms ?? 0
  store.set(s => ({ ...s, details: { ...s.details, [kind]: { ...(s.details[kind] ?? {}),
    [id]: { status: 'loading', ver, data: s.details[kind]?.[id]?.data ?? null } } } }))
  // a task by its slug, or one folder of it (a closed copy the files view opened from the search); the Activity of a
  // point by its row key, fresh after a note or an attachment (the server keeps a feed 20 s)
  const res = kind === 'inbox' ? await api.inbox(id) : kind === 'activity' ? await api.activity(id, fresh)
    : id.includes('/') ? await api.task(id.split('/').pop(), id) : await api.task(id)
  const entry = res.ok ? { status: 'ok', data: res.data, ver } : { status: 'error', error: errorText(res.error, T()), ver }
  if (res.status === 401) failNote(res)
  store.set(s => ({ ...s, details: { ...s.details, [kind]: { ...(s.details[kind] ?? {}), [id]: entry } } }))
}

/** A file as standard base64, read in the browser (an attachment of Work through); null when it cannot be read */
function fileBase64(file) {
  return new Promise(resolve => {
    const reader = new FileReader()
    reader.onload = () => {
      const url = String(reader.result ?? '')
      const at = url.indexOf(',')
      resolve(at >= 0 ? url.slice(at + 1) : null)
    }
    reader.onerror = () => resolve(null)
    reader.readAsDataURL(file)
  })
}

function today() {
  return Date.now()
}

/** The launch block after a save: from the answer where it carries one, else read from the state; the
 *  cached recommendations go, since the switches or bands behind them may have changed */
async function freshLaunch(r) {
  const launch = r.launch ?? (await api.state()).data?.launch
  clearRoutes(launch)
}

// the generation of the recommendation cache: every clear counts it up, so an answer to a request sent
// before the clear is dropped instead of bringing back a recommendation made under the old settings
let routeGen = 0

// the briefs the Work through page writes ahead on this page load (logic.js prepRunner): one at a time, each key once,
// quietly (no toast) and within the hour's budget (describe_run ahead); the answer's describe view goes to the store
// the work pages whose Jev order Prio asked for on this page load (ctl.flowPrioOrder: once each)
const prioAsked = new Set()

const prepAhead = prepRunner(async key => {
  const res = await api.action('describe_run', { key, ahead: true })
  if (res.ok && res.data?.describe) store.set(s => ({ ...s, describe: { ...s.describe, [key]: { key, ...res.data.describe } } }))
  return !!res.ok
})

/** The ticker block an answer carries, into the store unless a newer one is already there (the event of
 *  the same change can arrive first); the answer itself goes back to the caller */
function tickerAnswer(r) {
  store.set(s => {
    if (newerTicker(s.ticker, r?.ticker)) return { ...s, ticker: r.ticker }
    return s
  })
  return r
}

/** The views block an answer carries: what was just switched off leaves the page at once, what comes back on
 *  comes with the pass the switch asked for; a page left that is no longer there goes to the start page */
function viewsAnswer(r) {
  if (!r?.views) return r
  store.set(s => (newerTicker(s.views, r.views) ? { ...s, views: r.views, model: machineModel(s.model, r.views) } : s))
  fixPage()
  return r
}

/** The workspaces block an answer carries; an area just switched off lets go of the filter that held it */
function workspacesAnswer(r) {
  if (!r?.workspaces) return r
  store.set(s => (newerTicker(s.workspaces, r.workspaces) ? { ...s, workspaces: r.workspaces } : s))
  const s = store.get()
  if (s.ui.area && (!workspacesOn(s) || areasOff(s).has(areaKey(s.ui.area)))) ctl.setArea(null)
  return r
}

// the timer that says how to restart by hand when the server has not come back (logic.js RESTART_SLOW_MS)
let restartTimer = null
// when the server this page last said hello to started (hello started_ms), and whether a reload for a restart made
// elsewhere is under way already (handlers.hello)
let serverStarted = null
let restartReload = false

/** A verb of Settings, Features, and its answer (featuresAnswer). An answer lost to a network error right after a
 *  change of a config feature counts as the restart it most likely caused (logic.js lostRestart): the page waits for
 *  the server's next hello, and says how to restart by hand after the fallback */
async function featuresVerb(verb, args) {
  const before = store.get().features
  const r = await act(verb, args)
  if (r) return featuresAnswer(r)
  if (refusals.get(args)?.error?.code === 'network') featuresRestart({ kind: 'answer', restart: lostRestart(verb, args, before) })
  return r
}

/** One step of the restart after a save of Settings, Features (logic.js restartStep): the phase goes to ui, a
 *  restart the server makes itself gets its timer; true when the page should load anew now */
function featuresRestart(event) {
  const was = store.get().ui.featuresRestart ?? null
  const next = restartStep(was, event)
  if (next.phase !== was) setUi({ featuresRestart: next.phase })
  if (next.phase === 'restarting' && was !== 'restarting') {
    clearTimeout(restartTimer)
    restartTimer = setTimeout(() => featuresRestart({ kind: 'timeout' }), RESTART_SLOW_MS)
  }
  if (next.phase !== 'restarting') clearTimeout(restartTimer)
  return next.reload
}

/** The features block an answer of a features verb carries, into the store; then the restart it asks for:
 *  "now" waits for the server's next hello, "needed" says how, "none" changed only what acts at once */
function featuresAnswer(r) {
  if (!r) return r
  if (r.features) store.set(s => ({ ...s, features: r.features }))
  featuresRestart({ kind: 'answer', restart: r.restart })
  return r
}

/** The guide block an answer carries, into the store unless a newer one is already there */
function guideAnswer(r) {
  if (r?.guide) store.set(s => (newerTicker(s.guide, r.guide) ? { ...s, guide: r.guide } : s))
  return r
}

/** A new launch block (or the old one where none came) and an empty recommendation cache */
function clearRoutes(launch) {
  routeGen += 1
  store.set(s => ({ ...s, launch: launch ?? s.launch, launchRoutes: {} }))
}

const ctl = {
  // the Chat's areas and the ways to an agent: setChatArea, pickAgent, openAgentConv, pageFor, pickRoom, walkFrom, walkTab
  ...chatAreaActions({ get: () => store.get(), setUi, save, jump: ref => act('tab_jump', { tab_ref: ref }, { quiet: true }) }),
  act,
  reply,
  ask,
  copy,
  dismissToast,
  // the notes under the bell, from the "+N more" toast: the count goes, the toasts still up stay
  openNotes() {
    store.set(s => ({ ...s, ...notesOpenedState(s) }))
    setUi({ drawer: 'notes' })
  },
  pauseToast: (id, why) => toastTimers.pause(id, why),
  resumeToast: (id, why) => toastTimers.resume(id, why),
  reload: async () => {
    const res = await api.reload(true)
    if (res.ok && res.data?.loading) store.set(s => ({ ...s, loading: res.data.loading }))
    else if (!res.ok) failNote(res)
  },
  select(key) {
    const s = store.get()
    // stage 3: where Work through is on a row opens in its one point view from Due too, the Due list as its walk and
    // To the list back to Due; clearing the selection stays
    if (key && pointViewOn(s)) {
      const due = s.ui.page === 'briefing' && workViewIn(s) === 'due'
      return ctl.openPoint(key, null, due ? pointList(dayQueue(areaScope(s).model), key, pointBack(s)) : null)
    }
    // the work tab without Due shows no day column to select in (a click on a tab's name, views/tabs.js): the row's
    // detail beside the page, Work through being off here
    if (workViewIn({ ...s, ui: { ...s.ui, page: 'briefing' } }) !== 'due') return ctl.peek(key, null)
    setUi({ selectedKey: key, focusKey: key, pageDetail: false, pane: s.layout === 'narrow' ? 'detail' : s.ui.pane })
    if (s.ui.page !== 'briefing') setUi({ page: 'briefing', info: s.ui.info?.beside ? null : s.ui.info })
    if (s.layout === 'narrow') requestAnimationFrame(() => window.scrollTo(0, 0))
    else requestAnimationFrame(() => document.querySelector('.detail-scroll')?.scrollTo?.(0, 0))
  },
  /** Open a row's detail next to the current page (a task on the tasks page); the page stays.
   *  `queue` is the list it was opened from, so the detail's foot offers the next one. Where Work through is on (stage
   *  3 of the one point view) the row opens in its one point view instead, any row (an issue, a pull request, a page's
   *  row: a point of its own where it stands nowhere), the queue as its walk and To the list back to the page */
  peek(key, from, queue = null, { keepFocus = false } = {}) {
    const s = store.get()
    if (key && pointViewOn(s)) return ctl.openPoint(key, null, pointList(queue, key, pointBack(s)))
    // the next of a list keeps the title the list was left from, so closing goes back there
    peekFrom = from ?? (queue ? peekFrom : null)
    setUi({ selectedKey: key, pageDetail: true, queue, pane: s.layout === 'narrow' ? 'detail' : s.ui.pane })
    requestAnimationFrame(() => {
      if (s.layout === 'narrow') window.scrollTo(0, 0)
      else document.querySelector('.detail-scroll')?.scrollTo?.(0, 0)
      // walking a list keeps the focus on its "next" button, so Enter goes on to the one after
      if (!keepFocus) document.getElementById('detail-title')?.focus({ preventScroll: true })
    })
  },
  /** The drawer of an inbox item or task on the Inbox and Tasks pages: `it` is the page row it was
   *  opened from (title, triage, actions), `prev` the item a task was opened from, for the way back. Where Work
   *  through is on (stage 1 of the one point view, logic.js pointViewOn) every such way opens the row in its one
   *  point view there instead (openPoint), from any page, card or drawer link; the drawer stays for a Bridge without */
  openItem(key, it = null, where = {}, prev = null, queue = null) {
    const s = store.get()
    if (pointViewOn(s)) return ctl.openPoint(key, null, pointList(queue, key, pointBack(s)))
    setUi({ drawer: 'item', item: { key, it, page: where.page ?? null, section: where.section ?? null, prev }, queue })
  },
  /** Stage 1 of the one point view: a row by its key on the work tab in Work through, in the middle where it stands
   *  there (logic.js pointOpen): its point at the level of all, its entry of Running now, its row in its group of Not
   *  now, else a point of its own (another area's row, a closed task, `file` the folder of a closed copy, a settled
   *  item). Whatever stood over the page (a drawer, the detail beside it, a tab's view) closes; the work tab shows
   *  Work through, kept as its view the way every switch keeps one (workViewGo). Stage 3: `list` the list the way came
   *  from (logic.js pointList), which the walk walks and To the list leads back from (flowListGo, flowListBack) */
  openPoint(key, file = null, list = null) {
    const s = store.get()
    const patch = pointOpen(s, key, file)
    if (!patch) return
    const go = workViewGo(s, 'flow')
    if (go.save) save('bridge-cockpit.workTab', go.view)
    if (s.ui.page !== 'briefing') ctl.setPage('briefing')
    setUi({ drawer: null, item: null, info: null, queue: null, pageDetail: false, selectedKey: null, tabView: null, inner: false, workView: go.view, ...patch,
      flowList: list })
  },
  /** The row k of the list the point in front came from, in the same view; the list and where it leads back stay */
  flowListGo(k) {
    const list = store.get().ui.flowList
    const to = list?.items?.[k]
    if (to) ctl.openPoint(to.key, null, { ...list, i: k })
  },
  /** To the list: back to where the list stood when the way opened the row (its page, or on the work tab the view and
   *  the place of Work through), the list let go */
  flowListBack() {
    const back = store.get().ui.flowList?.back ?? null
    setUi({ flowList: null })
    if (!back) return ctl.flowOverview()
    if (back.page && back.page !== 'briefing') return ctl.setPage(back.page)
    // the work tab's view it stood in (Due, Work through) is kept the way every switch keeps one
    const go = back.ui.workView ? workViewGo(store.get(), back.ui.workView) : null
    if (go?.save) save('bridge-cockpit.workTab', go.view)
    setUi({ flowPlan: null, ...back.ui, ...(go ? { workView: go.view } : {}) })
  },
  closeItem() {
    setUi({ drawer: null, item: null, queue: null })
  },
  /** The next entry of the list a detail was opened from (ui.queue), opened the way its list opens it:
   *  beside the page ('peek') or in the item drawer ('item'); the queue stays, so the flow goes on */
  openNext(next) {
    const queue = store.get().ui.queue
    if (!next) return
    // a row of the Today list opens in the center, as its click does
    if (next.how === 'select') return ctl.select(next.key)
    if (next.how === 'item') {
      setUi({ pageDetail: false, selectedKey: null })
      return ctl.openItem(next.key, next.it ?? null, next.where ?? {}, null, queue)
    }
    if (store.get().ui.drawer === 'item') setUi({ drawer: null, item: null })
    ctl.peek(next.key, null, queue, { keepFocus: true })
  },
  // any other page item (a table row, a resource tile, a gauge): its detail in a drawer. Where Work through is on, an
  // item that stands on its page as a row (an application, an issue) opens as its point (stage 1, logic.js infoPoint);
  // one that is no row (a gauge, a date, a machine) keeps its drawer. A point's own steps stand in its Steps tab
  // (stage 3), so no way opens this drawer for them any more. A row of the GitHub list (`beside`, views/github.js)
  // opens in a column beside its list instead, never as a point and never over the list: the list stays on the left
  // to click the next row, `walk` the rows as the list showed them for back, next, n and p (logic.js ghWalkAt)
  openInfo(it, page, section, { beside = false, walk = null } = {}) {
    const s = store.get()
    if (beside) {
      setUi({ drawer: null, item: null, pageDetail: false, selectedKey: null, queue: null,
        info: { it, page, section, beside: true, on: s.ui.page, walk }, pane: s.layout === 'narrow' ? 'detail' : s.ui.pane })
      requestAnimationFrame(() => {
        if (s.layout === 'narrow') window.scrollTo(0, 0)
        else document.querySelector('.col-detail .detail-scroll')?.scrollTo?.(0, 0)
      })
      return
    }
    const key = pointViewOn(s) ? infoPoint(s, it) : null
    if (key) return ctl.openPoint(key)
    setUi({ drawer: 'info', info: { it, page, section } })
  },
  closeInfo() {
    // the column beside the GitHub list gives its room back to the list (on a phone: back to the list)
    setUi(ui => ({ drawer: null, info: null, pane: ui.info?.beside ? 'day' : ui.pane }))
  },
  closePeek() {
    setUi({ pageDetail: false, selectedKey: null, queue: null, pane: 'day' })
    const back = peekFrom
    peekFrom = null
    if (back?.isConnected) requestAnimationFrame(() => back.focus())
  },
  focusRow(key) {
    if (store.get().ui.focusKey !== key) setUi({ focusKey: key })
  },
  togglePick(key) {
    setUi(ui => ({ picked: ui.picked.includes(key) ? ui.picked.filter(k => k !== key) : [...ui.picked, key] }))
  },
  clearPicks: () => setUi({ picked: [] }),
  toggleSection: id => setUi(ui => ({ expanded: { ...ui.expanded, [id]: !ui.expanded[id] } })),
  jevRun: (force, cacheOnly) => api.post('/api/jev/run', { force: !!force, ...(cacheOnly ? { cache_only: true } : {}) }),   // Jev tab, scripts/web/jev/page.js
  setPage(id) {
    const s = store.get()
    // as cmux the agents have no page: their way (the band, a card, a stored page) opens the Chat on its A2A area
    id = ctl.pageFor(id)
    // Work through was a page (@flow) and is a view of the work tab now: a stored page or a link leads there. Where it
    // lists the live sessions, every way to the Sessions tab (a link, a note, the band, the tour, an area's number)
    // leads to its Running now in the middle (round 6, logic.js flowPageFor)
    const flowTo = flowPageFor(id, s)
    if (flowTo) {
      const go = workViewGo(s, flowTo.view)
      if (go.save) save('bridge-cockpit.workTab', go.view)
      setUi({ workView: go.view, ...(flowTo.flowView ? { flowView: flowTo.flowView, flowRunId: null, flowPlan: null } : {}) })
      id = flowTo.page
    }
    // a page of group day has no tab: a tile or link to it opens Today, where its sections stand, or without Due the
    // start page, whose last shelves they are
    if ((s.model?.pages ?? []).some(p => p.id === id && p.group === 'day')) id = dayPagesOnWork(workViewsIn(s)) ? 'briefing' : START_PAGE
    // what is open in the data rooms stands on the Data Rooms page
    if ((s.model?.pages ?? []).some(p => p.id === id && p.group === 'rooms')) id = DATA_ROOMS_PAGE
    // a page of group settings (the Setup page) has none either: it opens Settings at its area
    const area = settingsAreaOf(s.model, id)
    if (area) {
      save('bridge-cockpit.settingsSection', area)
      setUi({ settingsSection: area })
      id = SETTINGS_PAGE
    }
    // the work page and the Jev tab are views of the work tab where a page of group work exists; with By source or
    // By Jev switched off the way lands in Work through (workViewGo, nothing stored), Jev's with Prio on the left
    const work = workPageOf(s.model?.pages)
    if (work && (id === work.id || (id === '@jev' && jevInWork(s)))) {
      const go = workViewGo(s, id === work.id ? 'area' : 'jev')
      if (go.save) save('bridge-cockpit.workTab', go.view)
      setUi({ workView: go.view })
      if (id === '@jev' && go.view === 'flow' && prioOn(s)) ctl.flowMode('prio')
      id = 'briefing'
    }
    save('bridge-cockpit.page', id)
    // a page with the tab column beside it closes the tab drawer a folded page opened
    const drawer = s.layout === 'wide' && railShown(id, s.rooms?.layout, s.ui.railHidden) && s.ui.drawer === 'tabs' ? null : s.ui.drawer
    setUi({ page: id, pageDetail: false, queue: null, drawer, pane: s.layout === 'narrow' ? 'day' : s.ui.pane, workersFilter: null,
      info: s.ui.info?.beside ? null : s.ui.info })
    pageSeen(id)
  },
  // the task check: on the page where inbox and tasks stand together (its tasks label chosen), else its own tab,
  // also where the work tab offers no By source (reviewHome with the views on offer); where Work through is on, its
  // page id leads to Check tasks there (setPage, flowPageFor)
  openReview() {
    const s = store.get()
    const home = reviewHome(s.model?.pages, T().workOrder.kinds, workViewsIn(s), s.work?.tab !== false)
    if (!home) return ctl.setPage(CHECK_PAGE)
    ctl.setPage(home.page)
    ctl.setWorkKind(home.label)
    if (workViewGo(store.get(), 'area').save) ctl.setWorkView('area')
  },
  // a page at one of its sections, its head brought into view once drawn (Not now's line of the GitHub rows); a
  // filter given (null: all rows) replaces the one the GitHub list of that section keeps
  openSection(page, section, ghFilter) {
    if (ghFilter !== undefined) ctl.setGhFilter(`${page}/${section}`, ghFilter)
    ctl.setPage(page)
    requestAnimationFrame(() => requestAnimationFrame(() => document.getElementById(`ps-${page}-${section}`)?.scrollIntoView({ block: 'start' })))
  },
  // the GitHub page's filter bar: one choice per section, kept in this browser; and the rows under their board or not
  setGhFilter(key, f) {
    const next = ghFilterKept({ ...store.get().ui.ghFilter, [key]: f ?? {} })
    save('bridge-cockpit.ghFilter', JSON.stringify(next))
    setUi({ ghFilter: next })
  },
  setGhGroup(on) {
    save('bridge-cockpit.ghGroup', on ? 'on' : 'off')
    setUi({ ghGroup: !!on })
  },
  // the Workers tab with a filter set (the machine whose workers a tile or a drawer asked for)
  openWorkers(filter) {
    ctl.setPage(WORKERS_PAGE)
    setUi({ workersFilter: filter ?? null })
  },
  setTheme(mode) {
    save('bridge-cockpit.theme', mode)
    applyTheme(mode)
    setUi({ theme: mode })
  },
  setShortcuts(on) {
    save('bridge-cockpit.shortcuts', on ? 'on' : 'off')
    setUi({ shortcuts: on })
  },
  setDrawer: name => setUi({ drawer: name }),
  // the settings page at one of its areas (start, look, launch), kept for the next visit
  setSettingsSection(id) {
    save('bridge-cockpit.settingsSection', id)
    setUi({ settingsSection: id })
  },
  openSettings(id) {
    if (id) ctl.setSettingsSection(id)
    ctl.setPage(SETTINGS_PAGE)
    setUi({ drawer: null })
  },
  /** A topic of the look-up card from the header's Help: Settings, Appearance, the card on that topic, in view */
  openLookup(topic) {
    setUi({ lookupTopic: topic, lookupAt: Date.now() })
    ctl.openSettings('look')
    setTimeout(() => document.querySelector('.lookup-pane')?.closest?.('.set-card')?.scrollIntoView?.({ block: 'start' }), 80)
  },
  setPane(pane) {
    setUi({ pane })
    requestAnimationFrame(() => window.scrollTo(0, 0))
  },
  setOpenMsg: ref => setUi({ openMsg: ref }),
  // the tab view: one agent tab large in the middle, its terminal read every 1.5 s (views/tabs.js TabView)
  openTabView: ref => setUi({ tabView: ref, openMsg: null }),
  openClaude: () => setUi({ tabView: '@control', openMsg: null }),
  // the Workers tab: the kept worker view, read again on every visit and every new model
  // with loadHistory and triageRun (logic.js createLoaders): a failed answer leaves a note or signs out
  ...loaders,
  // an agent opens on its latest conversation; "new chat" starts empty
  openHistory: () => { setUi({ drawer: 'history' }); ctl.loadHistory() },
  // the inverse of a close: a task back with the status it had (the toast), or as doing or backlog by choice
  undo: async (u, as = u.args?.as ?? 'doing') => {
    const args = u.verb === 'task_reopen' ? { ...u.args, as, ...(as === 'backlog' ? { note: T().undoBacklogNote } : {}) } : { ...u.args }
    const r = await act(u.verb, args)
    ctl.loadHistory()
    return r
  },
  // one agent, from wherever it is named (the start page's agents): its latest conversation where agents stand
  openAgent: peer => {
    ctl.pickAgent(peer)
    ctl.setPage(AGENTS_PAGE)
  },
  newAgentChat: peer => setUi({ agentPeer: peer, agentConv: null }),
  pickAgentConv: conv => {
    const c = (store.get().agents?.convs ?? []).find(x => x.id === conv)
    setUi({ agentConv: conv, agentPeer: c?.peer ?? store.get().ui.agentPeer })
  },
  setAgentMode: mode => setUi({ agentMode: mode }),
  // the list of agents beside the conversation folds away for more room; kept in this browser
  toggleAgentsList: () => {
    const hidden = !store.get().ui.agentsListHidden
    save('bridge-cockpit.agentsList', hidden ? 'hidden' : 'shown')
    setUi({ agentsListHidden: hidden })
  },
  // the agent tab column beside the work and the chat folds behind the header's Tabs button; kept in this browser.
  // Pinned back from its drawer, the drawer closes: the column stands beside the page again
  toggleRail: () => {
    const hidden = !store.get().ui.railHidden
    save('bridge-cockpit.rail', hidden ? 'hidden' : 'shown')
    setUi({ railHidden: hidden, drawer: hidden ? store.get().ui.drawer : null })
  },
  // an answer that went out to a tab from the page: its row says so until the tab moved on (views/reply.js)
  // the mark carries the occurrence of the question (logic.js answerMark), so the same words asked again are not hidden
  markAnswered: (ref, mark) => setUi(ui => ({ answered: { ...pruneAnswered(ui.answered, Date.now()), [ref]: { ...mark, ms: mark?.ms ?? Date.now() } } })),
  // a name of its own for a tab or a workspace: the field stands in its sidebar row until saved or cancelled
  startRename: (kind, id) => setUi({ renaming: { kind, id } }),
  stopRename: () => setUi({ renaming: null }),
  // organize with AI: one proposal at a time; nothing is ticked until a person ticks it, nothing applied unticked
  organizePropose: async () => {
    if (store.get().ui.organize?.busy) return
    setUi({ organize: { busy: true, applying: false, proposal: null, ticks: {}, result: null } })
    const r = await act('organize_propose', {})
    setUi(ui => (ui.organize ? { organize: r?.proposal ? { ...ui.organize, busy: false, proposal: r.proposal } : null } : {}))
  },
  organizeToggle: id => setUi(ui => (ui.organize ? { organize: { ...ui.organize, ticks: organizeTicks.toggle(ui.organize.ticks, id) } } : {})),
  organizeTickAll: () => setUi(ui => (ui.organize ? { organize: { ...ui.organize, ticks: organizeTicks.all(ui.organize.proposal) } } : {})),
  organizeTickGroup: (ref, on) => setUi(ui => {
    const o = ui.organize
    const group = o && organizeGroups(o.proposal, roomsOf(store.get())).find(g => g.ref === ref)
    return group ? { organize: { ...o, ticks: organizeTicks.group(o.ticks, group, on) } } : {}
  }),
  organizeApply: async () => {
    const o = store.get().ui.organize
    const items = organizeTicks.ids(o?.ticks, o?.proposal)
    if (!o || o.applying || !items.length) return
    setUi({ organize: { ...o, applying: true } })
    const r = await act('organize_apply', { proposal: o.proposal.id, items })
    setUi(ui => (ui.organize ? { organize: { ...ui.organize, applying: false, ticks: {},
      result: r ? { applied: r.applied ?? [], skipped: r.skipped ?? [], failed: r.failed ?? [] } : ui.organize.result } } : {}))
  },
  organizeClose: () => setUi({ organize: null }),
  setRoomsSort: sort => {
    save('bridge-cockpit.roomsSort', sort)
    setUi({ roomsSort: sort })
  },
  // the walk through the tabs that want you (logic.js tabWalkView): Work through starts it on the first,
  // a tab picked in the sidebar starts it there; the open tab's bar goes on without taking a new order
  // the walk through the tabs that want you, of the area only when one is chosen
  // (pickRoom, walkFrom and walkTab stand in views/nav.js chatAreaActions: a room shows on the Chat's Work area)
  startWalk: () => ctl.walkFrom(walkRefs(areaScope(store.get()).tabs?.tabs)),
  walkFocused: () => setUi({ walkFocus: false }),
  // the focus of the start page moves to this entry of its queue (views/focus.js, logic.js focusIndex)
  focusWalk: (id, i) => setUi({ focusAt: { id, i } }),
  // the task and inbox pages: filter by the triage, sort again on a click (scripts/web/triage.js)
  // the day column's height, measured by the column itself: how many rows its sections fill up to
  setDayHeight: px => { if (store.get().ui.dayHeight !== px) setUi({ dayHeight: px }) },
  setTriageFilter: f => setUi({ triageFilter: f }),
  // sending is always the user's click: nothing here goes out on its own
  agentSend: async (peer, text, mode, conv) => {
    const r = await act('a2a_ask', { peer, text, mode, ...(conv ? { conv } : {}) })
    if (r?.conv) setUi({ agentConv: r.conv, agentPeer: peer })
    return !!r
  },
  agentPoll: conv => act('a2a_poll', { conv }),
  // removes the conversation here only; the agent is not told
  agentForget: async conv => {
    const r = await act('a2a_forget', { conv })
    if (r) setUi(ui => ({ agentConv: ui.agentConv === conv ? null : ui.agentConv }))
    return !!r
  },
  // "Seen" on a finding (a job, worker:<host>:<id>, or a page row): grey until it changes; and its "show again"
  async ackFinding(key, on) {
    if (await act(on ? 'finding_ack' : 'finding_unack', { key }) && key.startsWith('worker:')) await ctl.loadWorkers()
  },
  loadWorkers: async () => {
    store.set(s => ({ ...s, workers: { ...s.workers, status: s.workers.data ? 'ok' : 'loading' } }))
    const res = await api.get('/api/workers')
    store.set(s => ({ ...s, workers: res.ok ? { status: res.data.view ? 'ok' : 'none', data: res.data.view, error: null }
      : { status: res.status === 404 ? 'none' : 'error', data: s.workers.data, error: res.error?.message ?? null } }))
  },
  // the tokens of the week (usage.py); the overview page reads them when it opens and with each new briefing
  // the order of a work page by Jev: without force only the last one (nothing leaves the machine), with force a new one
  jevRank: async (page, force) => {
    if (force) store.set(s => ({ ...s, jevOrder: { ...s.jevOrder, [page]: { ...(s.jevOrder[page] ?? {}), running: true, error: null } } }))
    const res = await api.post('/api/jev/rank', { page, force: !!force })
    store.set(s => ({ ...s, jevOrder: { ...s.jevOrder, [page]: res.ok ? { order: res.data.order, error: null, running: false }
      : { order: s.jevOrder[page]?.order ?? null, error: res.error?.message ?? 'error', running: false } } }))
    if (force && res.ok && res.data.order) ctl.setWorkView('jev')
  },
  // a click on the switch, or a way that names a view (jevRank, openReview): a view switched off is shown as the tab's
  // fallback and never stored (workViewGo)
  setWorkView: v => { const go = workViewGo(store.get(), v); if (go.save) save('bridge-cockpit.workTab', go.view); setUi({ workView: go.view }); pageSeen('briefing') },
  // the files tab: on its search with the words of the command box (`q` text), else walking the active files (the
  // focus's way on with cockpit.focus_to_files)
  openFiles(q = null) {
    setUi(typeof q === 'string' ? { dossierOpen: null, filesQ: q, filesWalk: false } : { dossierOpen: null, filesWalk: true })
    ctl.setPage(FILES_PAGE)
  },
  dossierWalk: (id, i) => setUi({ dossierAt: { id, i }, dossierOpen: null, filesWalk: true }),
  // the files tab back on its search, the walk off and no record open
  filesHome: () => setUi({ filesWalk: false, dossierOpen: null }),
  // a record of the list on the left opens beside it, the walk off: its Next and Previous walk that list (round 6d);
  // a closed one by its folder, since a slug can be open and closed at once
  openRecord: (slug, path) => setUi({ dossierOpen: String(path ?? '').startsWith('work/done/') ? path : slug, filesWalk: false }),
  // the records of its start: read again when a minute old, the last ones shown meanwhile
  async loadRecords() {
    const had = store.get().records
    if (had?.status === 'loading' || (had?.status === 'ok' && Date.now() - had.at < 60000)) return
    store.set(s => ({ ...s, records: { status: 'loading', data: s.records?.data ?? null, error: null, at: s.records?.at ?? 0 } }))
    const res = await api.records()
    store.set(s => ({ ...s, records: res.ok ? { status: 'ok', data: res.data, error: null, at: Date.now() }
      : { status: 'error', data: s.records?.data ?? null, error: errorText(res.error, T()), at: Date.now() } }))
  },
  // a filter of the start (its words, state, kind); new words ask the server's search too, once typing rests
  setFilesFilter(patch) {
    setUi(patch)
    if (!('filesQ' in patch)) return
    clearTimeout(filesTyping)
    const words = String(patch.filesQ ?? '').replace(/\s+/g, ' ').trim()
    if (words.length >= 2) filesTyping = setTimeout(() => ctl.findFiles(words, 'start'), 300)
    else store.set(s => ({ ...s, find: null }))
  },
  // the question to the AI over the records the start lists, never one the block list holds back (logic.js askPlan,
  // the server checks again); its answer stands on the start until closed
  async askRecords(text, paths) {
    store.set(s => ({ ...s, filesAsk: { status: 'loading', data: null, error: null } }))
    const res = await api.action('files_ask', { text, paths })
    if (res.status === 401) failNote(res)
    store.set(s => ({ ...s, filesAsk: res.ok ? { status: 'ok', data: res.data?.ask ?? null, error: null }
      : { status: 'error', data: null, error: errorText(res.error, T()) } }))
  },
  clearFilesAsk: () => store.set(s => ({ ...s, filesAsk: null })),
  // a page's search (views/pages.js PageSearch): every day before by the words typed, an answer for words no longer
  // asked is dropped; the question to the AI with the same words, its answer stands until closed
  // days: the {from, to} of a log page's time range, the history read only for those days
  async searchTimeline(q, days = null) {
    const words = String(q ?? '').replace(/\s+/g, ' ').trim()
    if (words.length < 2) return
    const key = `${words}|${days?.from ?? ''}|${days?.to ?? ''}`
    store.set(s => ({ ...s, timeline: { q: words, key, status: 'loading', data: null, error: null } }))
    const res = await api.timeline(words, days)
    if (store.get().timeline?.key !== key) return
    store.set(s => ({ ...s, timeline: res.ok ? { q: words, key, status: 'ok', data: res.data, error: null }
      : { q: words, key, status: 'error', data: null, error: res.error?.message ?? String(res.status) } }))
  },
  clearTimeline: () => store.set(s => ({ ...s, timeline: null })),
  // a log page's time range (views/logrange.js): the rows of the days asked, the last answer standing while the next
  // loads; an answer for days no longer asked is dropped
  async loadLogRange({ from = null, to = null, commits = null } = {}) {
    store.set(s => ({ ...s, logRange: { from, to, commits, status: 'loading', data: s.logRange?.data ?? null, error: null } }))
    const res = await api.logRange({ from, to, commits })
    const now = store.get().logRange
    if (now?.from !== from || now?.to !== to) return
    store.set(s => ({ ...s, logRange: res.ok ? { from, to, commits, status: 'ok', data: res.data, error: null }
      : { from, to, commits, status: 'error', data: s.logRange?.data ?? null, error: res.error?.message ?? String(res.status) } }))
  },
  // the text of rows of the range by id, each asked once per answer; an answer the log changed since loads the range anew
  async loadLogText({ rev, ids }) {
    const have = store.get().logText
    const want = ids.filter(id => !(have?.rev === rev && (id in have.texts || logTextAsked.has(`${rev}:${id}`))))
    if (!want.length) return
    for (const id of want) logTextAsked.add(`${rev}:${id}`)
    const res = await api.logRange({ ids: want.slice(0, 200), rev })
    if (res.status === 409) { const r = store.get().logRange; if (r) ctl.loadLogRange({ from: r.from, to: r.to, commits: r.commits ?? null }); return }
    if (!res.ok) { for (const id of want) logTextAsked.delete(`${rev}:${id}`); return }
    store.set(s => ({ ...s, logText: { rev, texts: { ...(s.logText?.rev === rev ? s.logText.texts : {}), ...res.data.texts } } }))
  },
  // the ids of the rows of the days loaded that hold every word, found on the server where the text is
  async loadLogHits({ q, rev, from = null, to = null }) {
    store.set(s => ({ ...s, logHits: { q, rev, status: 'loading', ids: [] } }))
    const res = await api.logRange({ q, rev, from, to })
    if (store.get().logHits?.q !== q || store.get().logHits?.rev !== rev) return
    if (res.status === 409) { const r = store.get().logRange; if (r) ctl.loadLogRange({ from: r.from, to: r.to, commits: r.commits ?? null }); return }
    store.set(s => ({ ...s, logHits: res.ok ? { q, rev, status: 'ok', ids: res.data.hits ?? [] } : { q, rev, status: 'error', ids: [] } }))
  },
  // the meetings, closed tasks and transcripts one entry each, those that hold the words (none: all of them)
  async loadLogEvents(q = '') {
    store.set(s => ({ ...s, logEvents: { q, status: 'loading', data: s.logEvents?.data ?? null, error: null } }))
    const res = await api.logRange({ sources: 'other', q: q || null })
    if (store.get().logEvents?.q !== q) return
    store.set(s => ({ ...s, logEvents: res.ok ? { q, status: 'ok', data: res.data, error: null }
      : { q, status: 'error', data: null, error: res.error?.message ?? String(res.status) } }))
  },
  async askTimeline(text, days = null) {
    store.set(s => ({ ...s, timelineAsk: { status: 'loading', data: null, error: null } }))
    const res = await api.action('timeline_ask', days ? { text, ...(days.from ? { since: days.from } : {}), ...(days.to ? { until: days.to } : {}) } : { text })
    if (res.status === 401) failNote(res)
    store.set(s => ({ ...s, timelineAsk: res.ok ? { status: 'ok', data: res.data?.timeline ?? null, error: null }
      : { status: 'error', data: null, error: errorText(res.error, T()) } }))
  },
  clearTimelineAsk: () => store.set(s => ({ ...s, timelineAsk: null })),
  // the Work through page: a card brought to the front by its id, a chip (its queue starts over), one more decision
  flowGo: (id, i) => setUi(ui => ({ flowAt: { id, i }, flowView: 'point', flowPlan: ui.flowAt?.id === id ? ui.flowPlan : null, flowList: null })),
  flowChip: chip => setUi({ flowChip: chip, flowAt: null }),
  flowDecided: () => setUi(ui => ({ flowDecided: (ui.flowDecided ?? 0) + 1 })),
  // the briefing's buckets: a bucket opened (its first point in front), a point of it brought to the front
  flowBucket: id => setUi({ flowBucket: id ?? null, flowBucketAt: null, flowView: 'buckets', flowSolo: null }),
  flowBucketGo: (id, i) => setUi({ flowBucketAt: { id, i }, flowView: 'buckets', flowSolo: null }),
  // a point answered on the card leaves its bucket at once (buckets.js answeredHere); entries older than a minute go
  flowAnswered: (key, bucket, then = null) => setUi(ui => ({ flowAnswered: { ...Object.fromEntries(Object.entries(ui.flowAnswered ?? {})
    .filter(([, a]) => Date.now() - (a?.ms ?? 0) < 60000)), [key]: { ms: Date.now(), bucket, ...(then ? { then } : {}) } } })),
  // the read marks (cockpit.flow.seen): points read, quietly (an open, Read, Mark all read), at once in the page and
  // then on the server in calls of at most 50 keys; a refusal leaves them unread, as the next state says
  flowSeen: async keys => {
    const list = [...new Set(keys ?? [])].filter(Boolean)
    if (!list.length) return false
    const at = Date.now()
    store.set(s => ({ ...s, seen: { ...s.seen, marks: { ...(s.seen?.marks ?? {}), ...Object.fromEntries(list.map(k => [k,
      { at, m: s.model?.moved?.[k] ?? {}, until: null, unread: false }])) } } }))
    for (let i = 0; i < list.length; i += 50) {
      const res = await api.action('seen_read', { keys: list.slice(i, i + 50) })
      if (!res.ok) { if (res.status === 401) failNote(res); return false }
    }
    return true
  },
  // Mark unread (More ▾, key U): it stays unread until it is opened again; Keep in focus: a doing task counts as active
  flowUnread: key => act('seen_unread', { key }),
  flowFocus: (key, on) => act('seen_focus', { key, on }),
  // To tab on a card: the jump goes out and is remembered for the return card; a driver that cannot jump shows the
  // tab's screen instead, and that asks nothing on the way back
  flowJump(card) {
    if (!card?.ref) return null
    if (!canTab(store.get(), 'focus')) return ctl.openTabView(card.ref)
    setUi({ flowJump: { key: card.key ?? null, ref: card.ref, title: card.title ?? card.ref, at: Date.now(), armed: false } })
    return act('tab_jump', { tab_ref: card.ref })
  },
  // every answer on the return card forgets the jump, Not yet too
  flowBack: () => setUi({ flowJump: null }),
  // Advise on a card: one read-only quick question about the row, its answer shown in the card (views/verbbar.js)
  flowAdvise: key => withBusy('ask:row', 'row', async () => {
    // asked from a card: the answer names the card's verb, never a key (quick.py system_text, origin flow)
    const res = await api.ask('row', { key }, { via: 'quick', model: store.get().ui.quickModel, origin: 'flow' })
    if (res.ok && res.data?.conv) {
      setUi({ flowAdvice: { key, conv: res.data.conv } })
      return true
    }
    failNote(res)
    return false
  }),
  flowAdviseClose: () => setUi({ flowAdvice: null }),
  // the briefs of the next cards, written ahead while one stands in front (prepAhead): a refusal ends the round, a key
  // that went out is not asked again on this page load. No timer: only a card coming up asks
  flowPrep: keys => prepAhead(keys),
  // the left column of Work through: a theme or an area entered (null: back to all of them), its overview first or,
  // from the walk bar, its first point; the ticks start over. Themes or areas; the overview again from a point; a
  // point ticked or not, the boxes of the left column and of the overview being one selection; a detail block
  // pulled in or folded again
  // (a plan of the instruction line belongs to the scope it was made for: another point or side drops it)
  flowSide: (id, view = 'overview') => setUi(ui => ({ flowSide: { ...(ui.flowSide ?? {}), [flowMode({ ...store.get(), ui })]: id ?? null },
    flowAt: null, flowView: view === 'point' ? 'point' : 'overview', flowPicked: [], flowPlan: null, flowList: null })),
  // a point of the left column's list: its side entered and that very point open in the middle, at its place `i` in the
  // side's walk (views/flowside.js SidePoints); the list stays beside it
  flowSidePoint: (side, id, i = 0) => setUi(ui => ({ flowSide: { ...(ui.flowSide ?? {}), [flowMode({ ...store.get(), ui })]: side ?? null },
    flowAt: { id, i }, flowView: 'point', flowPicked: [], flowPlan: ui.flowAt?.id === id ? ui.flowPlan : null, flowList: null })),
  flowMode: mode => { save('bridge-cockpit.flowMode', mode); setUi({ flowMode: mode, flowAt: null, flowView: 'overview', flowPicked: [], flowPlan: null, flowList: null }) },
  flowOverview: () => setUi(ui => ({ flowView: 'overview', flowPlan: ui.flowView === 'overview' ? ui.flowPlan : null, flowList: null })),
  // round 4: an entry of Running now opened in the middle, a group of Not now shown as a list there with its own ticks
  // an entry of Running now remembers whether it was opened from the list of them, so Back leads there again
  flowRun: id => setUi(ui => ({ flowView: 'run', flowRunId: id ?? null, flowRunFrom: ui.flowView === 'running' ? 'running' : 'overview', flowPlan: null,
    flowList: null })),
  flowRunning: () => setUi({ flowView: 'running', flowRunId: null, flowPlan: null, flowList: null }),
  flowLeft: reason => setUi(ui => ({ flowView: 'left', flowLeft: reason ?? null, flowLeftAt: null, flowLeftPicked: ui.flowLeft === reason ? ui.flowLeftPicked : [],
    flowPlan: null, flowList: null })),
  // stage 1: a row of the group open shown in the one point view (a title of the list, the walk bar), its place kept
  flowLeftOpen: (key, i = 0) => setUi(ui => ({ flowView: 'left', flowLeftAt: { id: key, i }, flowPlan: ui.flowLeftAt?.id === key ? ui.flowPlan : null, flowList: null })),
  // stage 2: the finished AI runs as a list in the middle, one of them in the one point view (its place kept)
  flowRead: () => setUi({ flowView: 'read', flowReadAt: null, flowPlan: null, flowList: null }),
  flowReadOpen: (id, i = 0) => setUi(ui => ({ flowView: 'read', flowReadAt: { id, i }, flowPlan: ui.flowReadAt?.id === id ? ui.flowPlan : null, flowList: null })),
  // stage 1: a row alone in the one point view (a report of the reports card, `from` the point it was opened from)
  flowSolo: (key, from = null) => setUi({ flowView: 'solo', flowSolo: { key, file: null, from }, flowPlan: null, flowList: null }),
  // stage 1: the line under the card instructs or asks; a question about the point goes the files view's way (askFile:
  // a free quick question with the point as data, `task` an open task only), its answer stands under the line
  flowLine: mode => setUi({ flowLine: mode === 'ask' ? 'ask' : 'instruct' }),
  flowAsk: (text, context, task, key) => withBusy('ask:point', 'free', async () => {
    const args = { text, ...(context ? { context } : {}), ...(task ? { task } : {}) }
    const res = await api.ask('free', args, { via: 'quick', model: store.get().ui.quickModel })
    if (res.ok && res.data?.conv) {
      setUi({ flowAsk: { key, conv: res.data.conv } })
      return { ok: true }
    }
    failNote(res)
    return { ok: false, error: res.error }
  }),
  flowAskClose: () => setUi({ flowAsk: null }),
  // round 6 c: the task check in the middle, its row under Not now
  flowCheck: () => setUi({ flowView: 'check', flowRunId: null, flowPlan: null, flowList: null }),
  flowLeftPick: (keys, on) => setUi(ui => {
    const picked = new Set(ui.flowLeftPicked ?? [])
    for (const k of keys ?? []) { if (on) picked.add(k); else picked.delete(k) }
    return { flowLeftPicked: [...picked] }
  }),
  // Back on for points due later: they are points again in this browser until their day (no server state, no undo)
  flowEarly(map) {
    const next = flowEarlyKept({ ...(store.get().ui.flowEarly ?? {}), ...(map ?? {}) }, isoDate(Date.now()))
    save('bridge-cockpit.flowEarly', JSON.stringify(next))
    setUi({ flowEarly: next })
    const n = Object.keys(map ?? {}).length
    if (n) pushNote({ text: T().flow.batch.summary({ counts: { back: n } }), tone: 'ok' })
  },
  // Merge in a batch: the kept task takes the others in, one undo per merged task (task_unmerge), under the bar it came from
  flowMerge: (keep, keys, from = 'overview') => ctl.flowBatch([{ verb: 'flow_merge', args: { keep, keys } }], from),
  // Prio: the order of the work page, asked read once per page load. Only the kept order: neither
  // Jev nor Haiku reads in by itself, a click does (flowPrioRead)
  async flowPrioOrder(page) {
    if (!page || prioAsked.has(page)) return
    prioAsked.add(page)
    const s = store.get()
    store.set(st => ({ ...st, jevOrder: { ...st.jevOrder, [page]: { ...(st.jevOrder[page] ?? {}), order: st.jevOrder[page]?.order ?? null, running: true, ranker: 'jev', error: null } } }))
    const res = await api.post('/api/jev/rank', { page })
    store.set(st => ({ ...st, jevOrder: { ...st.jevOrder, [page]: res.ok ? { order: res.data.order, error: null, running: false }
      : { order: st.jevOrder[page]?.order ?? null, error: res?.error?.message ?? 'error', running: false, ranker: 'jev' } } }))
  },
  // Prio: Read in with Jev or Read in with Haiku at its foot, a new order of every point the view shows (prioRows),
  // busy until it answers; the newest order wins, whichever ranker made it
  async flowPrioRead(page, ranker) {
    if (!page || !['jev', 'haiku'].includes(ranker) || store.get().jevOrder?.[page]?.running) return
    prioAsked.add(page)
    store.set(s => ({ ...s, jevOrder: { ...s.jevOrder, [page]: { ...(s.jevOrder[page] ?? {}), order: s.jevOrder[page]?.order ?? null, running: true, ranker, error: null } } }))
    const res = await api.post('/api/jev/rank', { page, force: true, ranker, rows: prioRows(store.get()) })
    store.set(s => ({ ...s, jevOrder: { ...s.jevOrder, [page]: res.ok ? { order: res.data.order, error: null, running: false }
      : { order: s.jevOrder[page]?.order ?? null, error: res?.error?.message ?? 'error', running: false, ranker } } }))
  },
  flowPick: (keys, on) => setUi(ui => {
    const picked = new Set(ui.flowPicked ?? [])
    for (const k of keys ?? []) { if (on) picked.add(k); else picked.delete(k) }
    return { flowPicked: [...picked] }
  }),
  // round 3: the tab under the card (it stays from point to point, kept in this browser), the filter of Activity
  flowTab: id => { save('bridge-cockpit.flowTab', id); setUi({ flowTab: id }) },
  flowFilter: id => setUi({ flowFilter: id }),
  // the Activity of a point: read when it opens, fresh after a note or an attachment
  loadActivity: (key, fresh = false) => loadDetail('activity', key, fresh),
  // the link of a document in a task's deliverables/, opened in a new tab (a Blob of invented text in the demo)
  docHref: (slug, path) => api.docHref(slug, path),
  // a note on the point through the server (task.py note, the inbox's note), then the feed read anew
  async flowNote(key, text) {
    const r = await act('note', { key, text })
    if (r?.ok) await loadDetail('activity', key, true)
    return r
  },
  // a document attached to the point's task (deliverables/): read here as base64, sent, the feed read anew; a refusal
  // says itself in a note
  flowAttach: (key, file) => withBusy(`attach:${key}`, 'flow_attach', async () => {
    const data = await fileBase64(file)
    if (!data) { pushNote({ text: T().errors.unreadable({}), tone: 'bad' }); return null }
    const res = await api.attach(key, file.name, data)
    if (!res.ok) { pushNote(actionFailNote(res, T())); return null }
    if (res.data?.flow_ai) store.set(s => ({ ...s, flow_ai: res.data.flow_ai }))
    pushNote({ text: T().flow.activity.attach.done(res.data?.attach?.path ?? file.name), tone: 'ok' })
    await loadDetail('activity', key, true)
    return res.data
  }),
  // the summary of the last week of a point's Activity, on a click: quiet, the refusal comes back to the pane
  flowSummary: key => withBusy(`summary:${key}`, 'flow_activity_summary', async () => {
    const res = await api.action('flow_activity_summary', { key })
    if (res.data?.flow_ai) store.set(s => ({ ...s, flow_ai: res.data.flow_ai }))
    if (!res.ok) { if (res.status === 401) failNote(res); return { ok: false, error: res.error } }
    const summary = res.data?.summary ?? null
    store.set(s => {
      const e = s.details.activity?.[key]
      return e?.data ? { ...s, details: { ...s.details, activity: { ...s.details.activity, [key]: { ...e, data: { ...e.data, summary } } } } } : s
    })
    return { ok: true, summary }
  }),
  // a sentence of the instruction line: the server's small model makes a plan of the verbs there are; nothing runs
  flowInstruct: (text, keys, point) => withBusy('flow:instruct', 'flow_instruct', async () => {
    const res = await api.action('flow_instruct', { text, keys, point: !!point })
    if (res.data?.flow_ai) store.set(s => ({ ...s, flow_ai: res.data.flow_ai }))
    if (!res.ok) { if (res.status === 401) failNote(res); return { ok: false, error: res.error } }
    setUi({ flowPlan: res.data?.plan ?? null })
    return { ok: true, plan: res.data?.plan ?? null }
  }),
  // the plan set or gone (Change, Discard, Run)
  flowPlan: plan => setUi({ flowPlan: plan ?? null }),
  // the themes: the points without one get theirs when the view shows them (themesAuto, each key once per page
  // load, quiet), a click orders all anew; a point moved or a theme named by hand wins over the model
  flowThemesAuto: keys => themesAuto(keys),
  flowThemes: (mode, keys) => withBusy('flow:themes', 'flow_themes_run', () => act('flow_themes_run', { mode, keys })),
  flowThemeMove: (key, theme) => act('flow_theme_move', { key, theme }),
  flowThemeNew: (key, name) => act('flow_theme_new', { key, name }),
  flowThemeRename: (theme, name) => act('flow_theme_rename', { theme, name }),
  // a batch of the overview, confirmed, or the steps of an instruction run (from 'instruct'): its calls one after the
  // other, each quiet, then one note with one undo for all, under the line that started it
  async flowBatch(calls, from = 'overview') {
    const undo = []
    let n = 0
    let said = null
    setUi({ flowBatch: { running: true, n: 0, undo: [], from } })
    quietNotesUntil = Infinity
    try {
      for (const a of calls ?? []) {
        const r = await act(a.verb, a.args, { quiet: true })
        if (!r?.ok) continue
        n += a.args.keys?.length ?? 1
        undo.push(...(r.undo ?? []))
        // a merge says what went into what, as the server words it
        if (a.verb === 'flow_merge' && typeof r.note === 'string') said = r.note
      }
    } finally {
      quietNotesUntil = Date.now() + BATCH_NOTE_GRACE_MS
    }
    setUi(ui => ({ flowBatch: { running: false, n, undo, from }, flowDecided: (ui.flowDecided ?? 0) + n }))
    // one toast says the batch; its one undo stands in the overview's line (views/flowlist.js), never twice
    if (n) pushNote({ text: calls.length === 1 && said ? said : T().flow.list.ran(n), tone: 'ok' }, { linger: 10000 })
    return { n, undo }
  },
  // the check-off block's one button (views/checkoff.js): one row_action per point, each by its row's own id since
  // the places move as points leave the list; the block says the result itself, so only a failure makes a note
  async checkoffBook(page, section, picks, onStep) {
    const done = []
    const undo = []
    const said = []
    for (const [i, x] of picks.entries()) {
      onStep?.(i + 1)
      const r = await act('row_action', { page, section, index: x.index, action: x.action, row: x.id, ...(x.text ? { text: x.text } : {}) }, { quiet: true })
      if (!r?.ok) continue
      done.push(x.id)
      // own words: the block says how the command understood them
      if (x.text && typeof r.note === 'string') said.push(r.note)
      undo.push(...(r.undo ?? []))
    }
    return { done, undo, said }
  },
  // a question about one point, answered in the point itself: no chat window opens. Its conversation id, null if refused
  checkoffAsk: (id, text, { conv = null, context = '', task = null } = {}) => withBusy(`checkoff:${id}`, 'free', async () => {
    const ui = store.get().ui
    const args = { text, ...(context ? { context } : {}), ...(task && !conv ? { task } : {}) }
    const res = await api.ask('free', args, { via: 'quick', model: ui.quickModel, ...(conv ? { conv } : {}), ...quickKeys(ui) })
    if (res.ok && res.data?.conv) return res.data.conv
    failNote(res)
    return null
  }, { refuse: true }),
  async checkoffUndo(list) {
    for (const u of list) await ctl.undo(u.undo)
  },
  // the batch taken back, every point of it
  async flowBatchUndo() {
    const b = store.get().ui.flowBatch
    setUi({ flowBatch: null })
    for (const u of b?.undo ?? []) await ctl.undo(u.undo)
  },
  // a chip behind the queue lists its files (views/dossier.js Shelves); null folds the list. `reveal`: picked from
  // the line of what the queue leaves out, far above, so the shelves scroll into view and the chip takes the focus
  // the search of the files view: an answer for words no longer asked is dropped. `from` 'start': asked by the start
  // of the files tab, which shows the hits in its own list (the results above a file leave them out)
  async findFiles(q, from = null) {
    if (personOf(store.get())) return store.set(s => ({ ...s, find: null }))   // the search reads the whole Bridge (access.py); their list filters by itself
    const words = String(q ?? '').replace(/\s+/g, ' ').trim()
    if (words.length < 2) return store.set(s => ({ ...s, find: { q: words, status: 'tooShort', data: null, error: null, from } }))
    store.set(s => ({ ...s, find: { q: words, status: 'loading', data: s.find?.data ?? null, error: null, from } }))
    const res = await api.find(words)
    if (store.get().find?.q !== words) return
    store.set(s => ({ ...s, find: res.ok ? { q: words, status: 'ok', data: res.data, error: null, from }
      : { q: words, status: 'error', data: null, error: res.error?.message ?? String(res.status), from } }))
  },
  clearFind: () => store.set(s => ({ ...s, find: null })),
  // a found file opens in the queue where it stands there, else beside it (a backlog task); a closed one always
  // beside it, by its folder, since a slug can be open and closed at once
  // under the area filter: in the filtered queue, one of another area beside it (logic.js fileOpen).
  // Outside the files tab the click opens that tab with the record (files.js fileClick); only where the files are
  // switched off an open task shows in the item drawer over the page (one opened from a drawer leads back to it)
  // Where Work through is on (stage 1, pointViewOn) a file opened from anywhere but the Files tab itself is its task's
  // one point view on the work tab (openPoint, a closed copy by its folder); in the Files tab it opens there, in the same
  // view (views/dossier.js)
  openFile(slug, path) {
    const s = store.get()
    const closed = typeof path === 'string' && path.startsWith('work/done/') ? path : null
    if (pointViewOn(s) && !(s.ui.page === FILES_PAGE && !s.ui.drawer && !s.ui.tabView)) return ctl.openPoint(`task:${slug}`, closed)
    const to = fileClick(s, slug, path)
    const from = s.ui.drawer === 'item' ? s.ui.item : null
    if (to.item) return from?.key === to.item ? undefined : ctl.openItem(to.item, null, {}, from)
    setUi(to.ui)
    if (to.page) ctl.setPage(to.page)
  },
  closeFile: () => setUi({ dossierOpen: null }),
  // one file of a task's folder (the Files drawer), read in place; `path` the folder of a closed copy, or null
  taskFile: (slug, file, path) => api.taskFile(slug, file, path),
  // a question in a file or about the results: a quick read-only chat with the file (or the list) as data;
  // `task` names an open task only (dossier.js), the server checks it again
  // a person's question: their text, nothing the page shows goes along (person_ask.py)
  personAsk: (text, conv) => withBusy('ask:free', 'free', async () => {
    const res = await api.ask('free', { text }, { via: 'quick', ...(conv ? { conv } : {}) })
    if (!res.ok) failNote(res)
    return res.ok
  }),
  askFile: (text, context, task) => withBusy('ask:free', 'free', async () => {
    const ui = store.get().ui
    const args = { text, ...(context ? { context } : {}), ...(task ? { task } : {}) }
    const res = await api.ask('free', args, { via: 'quick', model: ui.quickModel, ...quickKeys(ui) })
    if (res.ok && res.data?.conv) {
      setUi({ tabView: '@ask', quickConv: res.data.conv, openMsg: null })
      return true
    }
    failNote(res)
    return false
  }),
  // a next step suggested for a file: read only, in a place of its own outside the chat lists; shown in the file
  suggestNext: (slug, context) => withBusy('ask:suggest', 'free', async () => {
    const res = await api.ask('free', { text: T().dossier.suggest.ask, ...(context ? { context } : {}), task: slug },
      { via: 'quick', place: 'suggest', model: store.get().ui.quickModel })
    if (res.ok && res.data?.conv) {
      setUi({ suggest: { slug, conv: res.data.conv } })
      return true
    }
    failNote(res)
    return false
  }),
  dismissSuggest: () => setUi({ suggest: null }),
  // only this click writes it: next: in STATUS.md with a dated note (verb task_set_next)
  async takeNext(key, text) {
    const r = await act('task_set_next', { key, text })
    if (r?.ok) setUi({ suggest: null })
    return !!r?.ok
  },
  // the Jev view of the work tab: the kept order, only the button orders anew
  jevWork: async (page, force) => {
    const res = await api.post('/api/jev/rank', { page, force: !!force })
    if (res.ok) store.set(s => ({ ...s, jevOrder: { ...s.jevOrder, [page]: { order: res.data.order, error: null, running: false } } }))
    return res
  },
  setWorkKind: k => { save('bridge-cockpit.workKind', k); setUi({ workKind: k }) },
  // the project chip of the start page, kept for the next visit
  // the start page's tiles: shown at once, kept on the server; a refused save puts the old choice back
  async setHomeTiles(ids, seen) {
    const before = store.get().home
    store.set(s => ({ ...s, home: { ...s.home, tiles: ids, seen: seen ?? s.home?.seen ?? null } }))
    if (!await act('home_tiles', { ids, ...(seen ? { seen } : {}) })) store.set(s => ({ ...s, home: before }))
  },
  // a question from the bridge's core: it stays in the core's panel, no chat window opens
  askQuiet: (text, conv) => withBusy('ask:core', 'free', async () => {
    const res = await api.ask('free', { text }, { via: 'quick', place: 'core', model: store.get().ui.quickModel, ...(conv ? { conv } : {}), ...quickKeys(store.get().ui) })
    if (res.ok && res.data?.conv) { setUi({ coreConv: res.data.conv }); return res.data.conv }
    failNote(res)
    return null
  }),
  // whether the core's conversation is a picture of the day (its first answer is the verdict in three lines)
  setCoreBrief: on => setUi(on ? { coreBrief: true, coreConv: null } : { coreBrief: false }),
  // a row pinned to the start page or taken off; shown at once, kept on the server
  async pin(key, on) {
    const before = store.get().home
    store.set(s => ({ ...s, home: { ...s.home, pins: on ? [...(s.home?.pins ?? []).filter(k => k !== key), key] : (s.home?.pins ?? []).filter(k => k !== key) } }))
    if (!await act('pin', { key, on })) store.set(s => ({ ...s, home: before }))
  },
  // the inner room behind the core: the knowledge graph, read when it opens
  // focus: a row key (task:<slug>) or a node path the room flies to once the net stands
  openInner: (focus = null) => setUi({ inner: true, innerFocus: typeof focus === 'string' ? focus : null, drawer: null, item: null, tabView: null }),
  closeInner: () => setUi({ inner: false, innerFocus: null }),
  graph: () => api.get('/api/graph'),
  graphNode: id => api.get(`/api/graph/node?id=${encodeURIComponent(id)}`),
  // a new filter empties the picks and lets go of a focus or a selection it hides (logic.js scopeKeep)
  setArea: a => {
    save('bridge-cockpit.area', a ?? '')
    save('bridge-cockpit.homeProject', '')
    const s = store.get()
    const ui = { ...s.ui, area: a || null, picked: [] }
    setUi({ area: ui.area, ...scopeKeep({ ...s, ui }) })
  },
  setPinnedOnly: on => {
    save('bridge-cockpit.pinnedOnly', on ? '1' : '0')
    const s = store.get()
    const ui = { ...s.ui, pinnedOnly: !!on, picked: [] }
    setUi({ pinnedOnly: ui.pinnedOnly, ...scopeKeep({ ...s, ui }) })
  },
  setTickerOnStart: on => { save('bridge-cockpit.tickerOnStart', on ? '1' : '0'); setUi({ tickerOnStart: !!on }) },
  // a number of the areas (logic.js areaJump): the area as the filter, then its page, Work in the view
  // asked for; the tabs that want you are walked from the first, the area's only
  goArea: (area, to) => {
    ctl.setArea(area)
    // the view for this visit only: the saved one stays the default (a click on the switch changes it); the
    // page view is measured once, by setPage
    if (to?.view) setUi({ workView: to.view })
    if (to?.page === FILES_PAGE) setUi({ dossierOpen: null, filesWalk: false })
    ctl.setPage(to?.page ?? 'briefing')
    // a number led into Work through (flow.js flowAreas): it opens on the overview of the points it counted
    if (to?.page === '@flow') ctl.flowOverview()
    if (to?.walk) {
      ctl.walkFrom(walkRefs((store.get().tabs?.tabs ?? []).filter(t => inProject(t, area))))
    }
  },
  // the page "Projects": its reading, the view, the open part, an answer
  ...delegationsActions({ get: () => store.get(), set: store.set, setUi, save, act: (verb, args, o) => reply(verb, args, { quiet: true, here: true, ...o }), undo: u => ctl.undo(u), read: q => api.delegations(q), problem: e => errorText(e, T()) }),
  // the Bridges page: its reading, the question being written and the one place it is sent from
  ...roundActions({ get: store.get, set: store.set, setUi, load, save, act, rounds: q => api.rounds(q), refusal: args => refusals.get(args)?.error, visible: () => document.visibilityState !== 'hidden', problem: e => errorText(e, T()) }),
  // the A2A traffic tab: the journal's Overview and Health (a2a_journal.py list and health); an answer for a filter
  // no longer asked for is dropped
  loadA2A: async ({ hours = 48, peer = '' } = {}) => {
    store.set(s => ({ ...s, a2a: { ...s.a2a, hours, peer, status: s.a2a.data ? 'ok' : 'loading' } }))
    const res = await api.get(`/api/a2a/traffic?${new URLSearchParams({ hours: String(hours), peer })}`)
    if (store.get().a2a.hours !== hours || store.get().a2a.peer !== peer) return
    store.set(s => ({ ...s, a2a: res.ok ? { ...s.a2a, status: 'ok', data: res.data, error: null }
      : { ...s.a2a, status: 'error', error: res.error?.message ?? null } }))
  },
  // one exchange as its chain (a2a_journal.py show), by task or message id
  // direction: an inbound and an outbound exchange may share a task id (a Bridge asking an agent of its own)
  openA2AExchange: async (id, direction = '') => {
    store.set(s => ({ ...s, a2a: { ...s.a2a, exchange: { status: 'loading', id, direction, data: null, error: null } } }))
    const res = await api.get(`/api/a2a/exchange?${new URLSearchParams({ id, ...(direction ? { direction } : {}) })}`)
    const now = store.get().a2a.exchange
    if (now?.id !== id || now?.direction !== direction) return
    store.set(s => ({ ...s, a2a: { ...s.a2a, exchange: res.ok ? { status: 'ok', id, direction, data: res.data.exchange, error: null }
      : { status: 'error', id, direction, data: null, error: res.error?.message ?? null } } }))
  },
  // the Log view: every event newest first (a2a_journal.py log); an answer for filters no longer asked for is dropped
  loadA2ALog: async (filters = {}) => {
    const f = { hours: 48, peer: '', direction: '', event: '', q: '', ...filters }
    const key = JSON.stringify(f)
    store.set(s => ({ ...s, a2a: { ...s.a2a, log: { ...(s.a2a.log ?? {}), status: s.a2a.log?.data ? 'ok' : 'loading', filters: f, key } } }))
    const params = Object.fromEntries(Object.entries(f).filter(([, v]) => v !== '' && v != null).map(([k, v]) => [k, String(v)]))
    const res = await api.get(`/api/a2a/log?${new URLSearchParams(params)}`)
    if (store.get().a2a.log?.key !== key) return
    store.set(s => ({ ...s, a2a: { ...s.a2a, log: res.ok ? { status: 'ok', data: res.data.log, error: null, filters: f, key }
      : { ...s.a2a.log, status: 'error', error: res.error?.message ?? null } } }))
  },
  // the A2A traffic tab's Follow up: a2a.py get for an outbound task (verb a2a_follow_up); the `a2a` event reloads the tab
  a2aFollowUp: (peer, task) => act('a2a_follow_up', { peer, task }),
  closeA2AExchange: () => store.set(s => ({ ...s, a2a: { ...s.a2a, exchange: null } })),
  // days: 7, 30 or 90; without it the range asked for last
  loadUsage: async days => {
    const n = [7, 30, 90].includes(days) ? days : store.get().usage.days ?? 7
    store.set(s => ({ ...s, usage: { ...s.usage, days: n, status: s.usage.data ? 'ok' : 'loading' } }))
    const res = await api.get(`/api/usage?days=${n}`)
    // an answer for a range no longer asked for is dropped
    if (store.get().usage.days !== n) return
    store.set(s => ({ ...s, usage: res.ok ? { status: 'ok', data: res.data.usage, error: null, days: n }
      : { status: 'error', data: s.usage.data, error: res.error?.message ?? null, days: n } }))
  },
  // the cloud costs (bridge-resources.py costs -> costs-view.json); read when the card shows, with each new
  // briefing and on its reload button. 404 or no view: nothing collected yet
  loadCosts: async () => {
    store.set(s => ({ ...s, costs: { ...s.costs, status: s.costs.data ? 'ok' : 'loading' } }))
    const res = await api.get('/api/costs')
    store.set(s => ({ ...s, costs: res.ok ? { status: res.data.view ? 'ok' : 'none', data: res.data.view ?? null, error: null }
      : { status: res.status === 404 ? 'none' : 'error', data: s.costs.data, error: res.error?.message ?? null } }))
  },
  // a month's cost statement for the picked project or persona (scripts/cost-ledger.py statement): from the closed
  // month or the kept view, read only; the card shows it and offers it as a copy or a file
  costStatement: async ({ month, center, persona }) => {
    const q = new URLSearchParams({ month, center: center || 'all', persona: persona || 'all', lang: language() })
    const res = await api.get(`/api/costs/statement?${q}`)
    return res.ok ? { ok: true, statement: res.data.statement } : { ok: false, error: res.error?.message ?? '' }
  },
  // the noise of the inbox (inbox.py stats + mute list); the overview page reads it when it opens and with each new briefing
  loadNoise: async () => {
    store.set(s => ({ ...s, noise: { ...s.noise, status: s.noise.data ? 'ok' : 'loading' } }))
    const res = await api.get('/api/inbox/noise')
    store.set(s => ({ ...s, noise: res.ok && res.data.noise ? { status: 'ok', data: res.data.noise, error: null }
      : { status: 'error', data: s.noise.data, error: res.ok ? null : res.error?.message ?? null } }))
  },
  async unmute(id) {
    if (await act('inbox_unmute', { id })) ctl.loadNoise()
  },
  openAsk: conv => setUi(ui => ({ tabView: '@ask', openMsg: null, quickConv: conv === undefined ? ui.quickConv : conv })),
  // the header's Ask on the Chat (round 6d C4): no window over the chat already open, the cursor goes into its field;
  // as cmux the chat comes to the right side first
  askHere: () => {
    if (chatAsWorkspaces(store.get()) && store.get().ui.room?.kind !== 'chat') ctl.pickRoom({ kind: 'chat' })
    setTimeout(() => document.getElementById('quick-input')?.focus(), 0)
  },
  // the chat as a tab of its own: the open conversation goes along, the window closes
  chatAsTab: () => { save('bridge-cockpit.page', CHAT_PAGE); setUi(ui => ({ page: CHAT_PAGE, tabView: null, pageDetail: false, info: ui.info?.beside ? null : ui.info })) },
  pickQuick: conv => setUi({ quickConv: conv }),
  // "all" under the questions: every one of the last days, the archived ones read once from the server
  showAllAsks: on => {
    setUi({ asksAll: !!on })
    if (on && store.get().chatArchive?.status !== 'ok') ctl.loadChatArchive()
  },
  loadChatArchive: async () => {
    store.set(s => ({ ...s, chatArchive: { status: 'loading', convs: s.chatArchive?.convs ?? [] } }))
    const res = await api.get(`/api/chats/archive?days=${ASK_ARCHIVE_DAYS}`)
    store.set(s => ({ ...s, chatArchive: res.ok ? { status: 'ok', convs: res.data.convs ?? [] } : { status: 'error', convs: s.chatArchive?.convs ?? [] } }))
  },
  newQuick: () => setUi({ quickConv: null }),
  // what a chat_tab start from the chat answered (inbox item and launch outcome), for its status line; the last few
  noteSent: rec => setUi(ui => ({ sent: [...(ui.sent ?? []).slice(-4), rec] })),
  // removes a chat with the Bridge from the list and from the server's file; nothing else knew of it
  quickForget: async conv => {
    const r = await act('quick_forget', { conv })
    if (r) setUi(ui => ({ quickConv: ui.quickConv === conv ? null : ui.quickConv }))
    return !!r
  },
  setQuickModel: m => { save('bridge-cockpit.quickModel', m); setUi({ quickModel: m }) },
  // the model and effort an agent tab starts with: one choice for every start block, kept in this browser
  setLaunchModel: m => { save('bridge-cockpit.launchModel', m); setUi({ launchModel: m }) },
  setLaunchEffort: e => { save('bridge-cockpit.launchEffort', e); setUi({ launchEffort: e }) },
  // the recommendation of Auto for the rows in view: once per key, again when a title changed; a failure stays quiet
  launchRoute: async items => {
    const keys = routesToFetch(items, store.get().launchRoutes)
    if (!keys.length) return
    const titles = new Map(items.map(x => [x.key, x.title]))
    const put = fn => store.set(s => ({ ...s, launchRoutes: { ...s.launchRoutes, ...Object.fromEntries(keys.map(k => [k, fn(k)])) } }))
    const gen = routeGen
    put(k => ({ title: titles.get(k), status: 'loading' }))
    const res = await api.route(keys)
    if (gen !== routeGen) return   // the cache was cleared meanwhile: this answer belongs to the old settings
    const routes = res.ok ? res.data?.routes ?? {} : {}
    put(k => (routes[k] ? { title: titles.get(k), status: 'ok', route: routes[k] } : { title: titles.get(k), status: 'error' }))
  },
  // the settings page: a change saves at once, only what changed; the state then carries the new values
  saveLaunch: async settings => {
    const r = await act('launch_settings', { settings })
    if (r) await freshLaunch(r)
    return r
  },
  resetLaunch: async () => {
    const r = await act('launch_settings_reset', {})
    if (r) await freshLaunch(r)
    return r
  },
  // the news ticker: settings save at once, the refresh and the editor return at once and end with a ticker event.
  // The editor (Claude Haiku) runs only from its button: nothing else calls tickerEdit
  saveTicker: async settings => tickerAnswer(await act('ticker_settings', { settings })),
  resetTicker: async () => tickerAnswer(await act('ticker_settings_reset', {})),
  // their answer carries the state of the start, and the thread's closing event can come before it: the
  // store takes both states from the ticker events alone, in order, and the button shows busy in between
  tickerRefresh: async () => act('ticker_refresh', {}),
  tickerEdit: async () => act('ticker_edit', {}),
  // the interest profile: keywords from the open tasks at once, or (llm) Haiku's line, only on its button;
  // a proposal the settings show until the owner saves it into the interests
  tickerProfile: async llm => tickerAnswer(await act('ticker_profile', { llm: !!llm })),
  // the area Workspaces of the settings page: a switch is kept beside the config, the rest goes through the engine
  workspaceSwitch: async (area, on) => workspacesAnswer(await act('workspace_switch', { area, on })),
  workspacesEnabled: async on => workspacesAnswer(await act('workspaces_enabled', { on })),
  workspaceActive: async (key, on) => workspacesAnswer(await act('workspace_active', { key, on })),
  workspacePlan: key => act('workspace_plan', { key }),
  workspaceDelete: async key => workspacesAnswer(await act('workspace_delete', { key })),
  // the area On this machine of the settings page: a page or a section on or off here, kept beside the config
  viewSwitch: async (kind, id, on) => viewsAnswer(await act('view_switch', { kind, id, on })),
  // Settings, On this machine, Terminal: a driver, none, or config to give the config back (verb terminal_choose)
  terminalChoose: async driver => {
    const r = await act('terminal_choose', { driver })
    if (r?.terminal) store.set(s => ({ ...s, terminal: r.terminal }))
    return r
  },
  // the decision guide: a reading returns at once and ends with a guide event; the switches save at once
  // what a waiting tab's pane in the chat shows: the reading, both, or the terminal; kept in this browser
  guideRead: async ref => guideAnswer(await act('guide_read', { tab_ref: ref })),
  // Settings, Features: a switch saves at once, a preset only after its confirm line, the reset forgets every change
  // never with a feature this cockpit does not offer (logic.js savableSettings); nothing left, nothing sent
  saveFeatures: settings => {
    const clean = savableSettings(settings, store.get().features?.items)
    return Object.keys(clean).length ? featuresVerb('features_save', { settings: clean }) : Promise.resolve(null)
  },
  applyFeaturePreset: preset => featuresVerb('features_preset', { preset }),
  resetFeatures: () => featuresVerb('features_reset', {}),
  // a change that waits for a restart: Restart now asks the server to restart itself (features_restart)
  restartFeatures: () => featuresVerb('features_restart', {}),
  saveGuide: async patch => guideAnswer(await act('guide_settings', patch)),
  resetGuide: async () => guideAnswer(await act('guide_settings_reset', {})),
  // the first-run tour: a step opens its page; the end goes back to where it began and is kept on the server
  tourStart: () => setUi(ui => ({ tour: { id: 'welcome', from: ui.page }, hints: false, drawer: null, item: null, tabView: null })),
  // the explain overlay: notes over the page as it stands; drawers and the tab window close, so it sees the page
  setHints: on => setUi(on ? { hints: true, drawer: null, item: null, tabView: null } : { hints: false }),
  // "What bothers you here?" of the explain window: the sentence with its place, kept as a proposal (verb explain_note);
  // the window says itself that it was noted
  explainNote: args => act('explain_note', args),
  tourGo(n) {
    const s = store.get()
    const step = tourSteps(s)[n]
    if (!s.ui.tour || !step) return
    if (step.page && step.page !== s.ui.page) {
      ctl.setPage(step.page)
      // the page a step shows is the tour's, not the person's: a reload mid-tour opens where it began
      if (s.ui.tour.from) save('bridge-cockpit.page', s.ui.tour.from)
    }
    setUi(ui => ({ tour: { ...ui.tour, id: step.id }, drawer: null, tabView: null }))
  },
  // "Set up first" on the welcome: the tour closes without being ended (the next visit offers it again) and the
  // Setup page opens instead of the page it began on; nothing is sent
  tourSetup(page) {
    setUi({ tour: null })
    if (typeof page === 'string' && page) ctl.setPage(page)
  },
  // the tour closes and the page goes back to where it began; nothing is sent
  tourClose() {
    const from = store.get().ui.tour?.from
    setUi({ tour: null })
    if (from && from !== store.get().ui.page) ctl.setPage(from)
  },
  async tourEnd(how) {
    ctl.tourClose()
    const r = await act('tour_done', { how, v: TOUR_VERSION })
    if (r?.tour) store.set(s => ({ ...s, tour: r.tour }))
  },
  async tourReset() {
    const r = await act('tour_reset', {})
    if (r?.tour) store.set(s => ({ ...s, tour: r.tour }))
  },
  setTickerPaused: on => { save('bridge-cockpit.tickerPaused', on ? '1' : '0'); setUi({ tickerPaused: !!on }) },
  tickerOpened: id => {
    const read = tickerRemember(store.get().ui.tickerRead, id)
    save('bridge-cockpit.tickerRead', JSON.stringify(read))
    setUi({ tickerRead: read })
  },
  askControl,
  setAskFallback: fb => setUi({ askFallback: fb }),
  closeTabView: () => setUi({ tabView: null }),
  tabScreen: (ref, since, fast) => api.tabScreen(ref, since, fast),
  tabHistory: (ref, q, before) => api.tabHistory(ref, q, before),
  askAbout: text => ask('free', { text }),
  // the live terminal: no busy mark and no note for a key, only when the tab took nothing (views/tabs.js TermScreen)
  termKeys: async (ref, steps) => {
    const res = await api.action('tab_keys', { tab_ref: ref, steps })
    if (!res.ok) pushNote(actionFailNote(res, T()))
    else if (!res.data.ok) pushNote({ text: res.data.note, tone: 'bad' })
    return !!res.ok && !!res.data.ok
  },
  github: (ref, fresh) => api.github(ref, fresh),
  issuePlan: ref => api.issue(ref),
  loadInbox: id => loadDetail('inbox', id),
  loadTask: slug => loadDetail('task', slug),
  async loadMore(pageId, sectionId) {
    const ver = store.get().model?.collected_ms
    const res = await api.page(pageId, sectionId)
    if (!res.ok) return failNote(res)
    // kept only while the model shows the same run (freshMore drops it on the next one)
    store.set(s => (s.model?.collected_ms === ver
      ? { ...s, more: { ...s.more, [`${pageId}/${sectionId}`]: { ...res.data, ver } } } : s))
  },
  async approveAll(keys) {
    const r = await act('approve_all', { keys, confirm: false })
    if (r?.confirm) setUi({ confirm: { kind: 'approve_all', count: r.confirm.count, keys } })
  },
  async confirmYes() {
    const c = store.get().ui.confirm
    setUi({ confirm: null })
    if (c?.kind === 'approve_all') await act('approve_all', { keys: c.keys, confirm: true })
    if (c?.kind === 'drop') {
      const r = await act('drop', { key: c.key, reason: c.reason })
      if (r?.muted) ctl.loadNoise()
    }
  },
  cancelConfirm: () => setUi({ confirm: null }),
  /** Ask why before dropping an inbox report; the item's source and key say what a mute would cover.
   *  The dialog opens at once, the item fills in when it has been read */
  async askDrop(row) {
    if (!row?.inbox_id) return
    setUi({ confirm: { kind: 'drop', key: row.key, title: row.title, reason: 'once', item: null } })
    const res = await api.inbox(row.inbox_id)
    if (res.ok) setUi(ui => ({ confirm: ui.confirm?.kind === 'drop' && ui.confirm.key === row.key ? { ...ui.confirm, item: res.data.item } : ui.confirm }))
  },
  // "runs on": a small dialog asks until when and on what; it acts through runs_on
  askRunsOn(rows, on = '') {
    const list = rows.filter(Boolean)
    if (!list.length) return
    setUi({ confirm: { kind: 'runs_on', keys: list.map(r => r.key), titles: list.map(r => r.title), until: null, on } })
  },
  async runsOn() {
    const conf = store.get().ui.confirm
    if (!conf || conf.kind !== 'runs_on' || !conf.until) return
    setUi({ confirm: null })
    await act('runs_on', { keys: conf.keys, until: conf.until, ...(conf.on.trim() ? { on: conf.on.trim() } : {}) })
  },
  setConfirm: patch => setUi(ui => ({ confirm: ui.confirm ? { ...ui.confirm, ...patch } : null })),
  review(keys, escalate = false, fresh = false) {
    return act('task_review', { ...(keys?.length ? { keys } : {}), ...(escalate ? { escalate: true } : {}),
      ...(fresh ? { fresh: true } : {}) })
  },
  keep: keys => act('task_keep', { keys }),
  setReview: patch => setUi(patch),
  toggleRvPick(key) {
    setUi(ui => ({ rvPicked: ui.rvPicked.includes(key) ? ui.rvPicked.filter(k => k !== key) : [...ui.rvPicked, key] }))
  },
  async snapshot(list) {
    const r = await act(list ? 'snapshot_list' : 'snapshot', {})
    if (r && list) setUi({ snapshotText: r.note })
  },
  // text: the person's sentence, which the server keeps where the row lives
  laterDays(row, days, text = '') {
    return act('later', { key: row.key, until: isoDate(today() + days * DAY), ...(text ? { text } : {}) })
  },
  laterMonday(row, text = '') {
    return act('later', { key: row.key, until: isoDate(nextMonday(today())), ...(text ? { text } : {}) })
  },
  rowAction(row, id) {
    switch (id) {
      case 'restart':
      case 'do':
        return act('do_it', { keys: [row.key] })
      case 'to_tab':
        return row.tab ? act('tab_jump', { tab_ref: row.tab.ref }) : null
      case 'drop':
        return row.inbox_id ? ctl.askDrop(row) : act('drop', { key: row.key })
      case 'done':
        return act('done', { key: row.key })
      case 'advise':
        return act('advise', { keys: [row.key] })
      case 'follow_up':
        return ask('follow_up', { key: row.key })
      case 'ask':
        return ask('row', { key: row.key })
      default:
        return null   // 'approved' is a label, not an action
    }
  },
  /** a v c b w on one row, refused like the mod's shortcuts */
  async letter(row, letter) {
    const t = T()
    if (!row) return pushNote({ text: t.noRow, tone: 'warn' })
    const plan = planShortcut([{ n: row.number || 0, letter }], () => row)
    return runPlan(plan)
  },
  async runCommand(text) {
    // ?words searches the files: the files tab opens on its search with the words; every code stays as it was
    const search = commandSearch(text)
    if (search !== null) {
      ctl.openFiles(search)
      if (search) await ctl.findFiles(search, 'start')
      return true
    }
    const codes = parseShortcut(text)
    if (!codes) {
      pushNote({ text: T().notCode(text.trim()), tone: 'warn' })
      return false
    }
    const s = store.get()
    // a number of a hidden row finds nothing; with the buckets on a number is the printed briefing's
    const byNumber = rowByNumber(s.model, indexRows(areaScope(s).model), flowBucketsOn(s))
    await runPlan(planShortcut(codes, n => byNumber.get(n)))
    return true
  },
  focusCommand() {
    document.getElementById('command-box')?.focus()
  },
}

async function runPlan(plan) {
  const t = T()
  const said = []
  const label = (n, row) => `${n} (${short(row.title, 30)})`
  for (const n of plan.missing) said.push(t.scMissing(n))
  for (const { n, row } of plan.jump) {
    await act('tab_jump', { tab_ref: row.tab.ref })
    said.push(t.scHasTab(n, short(row.title, 30)))
  }
  for (const { n, row, reason } of plan.refused) {
    said.push(`${label(n, row)}: ${{ approved: t.scApproved, waiting: t.scWaiting, stream: t.scStream }[reason] ?? t.scOnlyYou}`)
  }
  for (const { row } of plan.later) await ctl.laterDays(row, 1)
  if (plan.decline.length) await act('settle', { keys: plan.decline.map(x => x.row.key), outcome: 'not_doing' })
  // an inbox entry asks why first, like the Drop button; one dialog at a time, so the first one
  const [ask, ...rest] = plan.askDrop
  if (ask) await ctl.askDrop(ask.row)
  for (const { n, row } of rest) said.push(`${label(n, row)}: ${t.scDropOne}`)
  if (plan.do.length) await act('do_it', { keys: plan.do.map(x => x.row.key) })
  if (plan.ws.length) await act('do_it', { keys: plan.ws.map(x => x.row.key), target: 'workspace' })
  if (plan.advise.length) await act('advise', { keys: plan.advise.map(x => x.row.key) })
  if (said.length) pushNote({ text: t.scResult(said.join(' · ')), tone: plan.refused.length || plan.missing.length ? 'warn' : 'info' })
}

// ---------------------------------------------------------------- keyboard (contract 7.3)

let gPending = false
let gTimer = null

function focusRowElement(key) {
  const el = document.querySelector(`[data-key="${CSS.escape(key)}"] .row-main`)
  if (el) {
    el.focus({ preventScroll: true })
    el.scrollIntoView({ block: 'nearest' })
  }
}

function moveFocus(step) {
  // the rows the page shows under its filters, never one they hide (Work, or the overview's waiting rows)
  const s = keyScope(store.get())
  if (!s) return
  const rows = displayedRows(s.model, s.ui.expanded, indexRows(s.model), s.ui.dayHeight ?? 0)
  if (!rows.length) return
  const at = rows.findIndex(r => r.key === s.ui.focusKey)
  const next = at < 0 ? (step > 0 ? 0 : rows.length - 1) : Math.min(rows.length - 1, Math.max(0, at + step))
  const key = rows[next].key
  setUi({ focusKey: key })
  requestAnimationFrame(() => focusRowElement(key))
}

function focusTabs() {
  const s = store.get()
  if (s.layout === 'medium' || (s.layout === 'wide' && !railOn(s))) setUi({ drawer: 'tabs' })
  else if (s.layout === 'narrow') setUi({ pane: 'tabs' })
  requestAnimationFrame(() => document.getElementById('tabs-column')?.focus())
}

// g a: to the start page, the focus on its areas (the chosen one, else the first line); a drawer open
// over the page closes, and with the shelf switched off the start page shows without a focus
function focusAreas() {
  if (store.get().ui.drawer) setUi({ drawer: null, item: null })
  if (store.get().ui.page !== START_PAGE) ctl.setPage(START_PAGE)
  const go = () => {
    const list = document.getElementById('home-areas-list')
    ;(list?.querySelector('button.home-area-pick[aria-pressed="true"]') ?? list?.querySelector('button.home-area-pick'))?.focus()
  }
  requestAnimationFrame(() => requestAnimationFrame(go))
}

function onKey(e) {
  const s = store.get()
  // the inner room keeps its own keys (inner.js)
  if (s.ui.inner) return
  // the tour keeps the keys while it runs: Escape skips it, the arrows go on and back
  if (s.ui.tour) {
    const n = tourSteps(s).length
    const i = tourIndex(s)
    if (e.key === 'Escape') ctl.tourEnd(i === n - 1 ? 'finished' : 'skipped')   // Esc on the last step is its Done
    else if (e.altKey || e.metaKey || e.ctrlKey) return   // Alt Left is the browser's back, never a step
    else if (e.key === 'ArrowRight' && i < n - 1) { e.preventDefault(); ctl.tourGo(i + 1) }
    else if (e.key === 'ArrowLeft' && i > 0) { e.preventDefault(); ctl.tourGo(i - 1) }
    return
  }
  // the explain overlay: Escape closes it, no other key acts on the page beneath
  if (s.ui.hints) {
    if (e.key === 'Escape') ctl.setHints(false)
    return
  }
  if (e.key === 'Escape') {
    if (s.ui.confirm) return ctl.cancelConfirm()
    if (s.ui.organize) return s.ui.organize.applying ? undefined : ctl.organizeClose()
    if (s.ui.tabView) return setUi({ tabView: null })
    if (s.ui.drawer) return setUi({ drawer: null, item: null, queue: s.ui.pageDetail ? s.ui.queue : null })
    if (s.ui.projectForm && s.ui.page === DELEGATIONS_PAGE) return e.isComposing ? undefined : ctl.projectForm(null)
    if (s.ui.projectPart && s.ui.page === DELEGATIONS_PAGE) return ctl.projectPart(null)
    if (s.ui.pageDetail && !isTypingTarget(e.target)) return ctl.closePeek()
    if (s.ui.info?.beside && s.ui.info.on === s.ui.page && !isTypingTarget(e.target)) return ctl.closeInfo()
    // with nothing open over it, Escape on Work, Chat or Sessions closes an open row or the picks first,
    // then lifts the area filter
    const step = isTypingTarget(e.target) ? null : escapeStep(s.ui)
    if (step === 'selection') return setUi({ selectedKey: null, picked: [] })
    if (step === 'area') return ctl.setArea(null)
    if (isTypingTarget(e.target)) e.target.blur()
    return
  }
  if (!s.ui.shortcuts) return
  // nothing acts on the list hidden behind an open drawer or confirmation (g t still focuses the tabs)
  if (s.ui.tabView) return
  if (!modalKeyAllowed(s.ui, e.key, gPending) || s.ui.organize) return
  if (isTypingTarget(e.target)) return
  if (e.altKey && !e.metaKey && !e.ctrlKey && /^Digit[1-9]$/.test(e.code)) {
    const ids = pageOrder(s)
    const id = ids[Number(e.code.slice(5)) - 1]
    if (id) {
      e.preventDefault()
      ctl.setPage(id)
    }
    return
  }
  if (e.metaKey || e.ctrlKey || e.altKey) return
  if (gPending) {
    gPending = false
    clearTimeout(gTimer)
    if (e.key === 't') {
      e.preventDefault()
      focusTabs()
    }
    if (e.key === 'a') {
      e.preventDefault()
      focusAreas()
    }
    return
  }
  const key = e.key
  // ? is Explain, the first item of Help in the header: its notes over the page (the look-up card is under Settings,
  // Appearance, Help names its topics)
  if (key === '?') {
    e.preventDefault()
    return ctl.setHints(true)
  }
  if (key === '/') {
    e.preventDefault()
    return ctl.focusCommand()
  }
  if (key === 'r') {
    e.preventDefault()
    return ctl.reload()
  }
  if (key === 'g') {
    gPending = true
    gTimer = setTimeout(() => { gPending = false }, 1500)
    return
  }
  // n / p beside the GitHub list: the list's walk, as the column's bar walks it
  if ((key === 'n' || key === 'p') && s.ui.info?.beside && s.ui.info.on === s.ui.page && !s.ui.drawer && s.ui.info.walk?.length) {
    const v = ghWalkAt(s.ui.info.walk, s.ui.info.it)
    const to = key === 'n' ? v?.next[0] : v?.prev
    e.preventDefault()
    return to ? ctl.openInfo(to, s.ui.info.page, s.ui.info.section, { beside: true, walk: s.ui.info.walk }) : undefined
  }
  // n / p in a detail opened from a list (beside the page or in the item drawer): walk that list
  // (the Today list walks its own rows: a row picked there is open in the center)
  const today = s.ui.page === 'briefing' && workViewIn(s) === 'due'
    && !s.ui.pageDetail && !s.ui.drawer && !!s.ui.selectedKey
  const walking = today || (s.ui.queue?.length && (s.ui.drawer === 'item' || (s.ui.pageDetail && !s.ui.drawer)))
  if ((key === 'n' || key === 'p') && walking) {
    const cur = s.ui.drawer === 'item' ? s.ui.item?.key : s.ui.selectedKey
    const shown = areaScope(s)   // the walk keeps to what the filters show
    const live = queueLiveKeys(shown.model, shown.more)
    const v = queueView(today ? dayQueue(shown.model) : s.ui.queue, cur, x => live.has(x.key))
    const to = key === 'n' ? v?.next[0] : v?.prev
    e.preventDefault()
    if (to) ctl.openNext(to)
    return
  }
  // n / p on the Chat page: the walk through the tabs that want you, as the open tab's bar walks it
  if ((key === 'n' || key === 'p') && s.ui.page === CHAT_PAGE) {
    const cur = s.ui.room?.kind === 'tab' ? s.ui.room.id : null
    const v = cur ? tabWalkView(areaScope(s).tabs?.tabs, s.ui.tabWalk, cur) : null
    e.preventDefault()
    if (!cur || !v) return key === 'n' ? ctl.startWalk() : undefined
    const to = key === 'n' ? v.next[0] : v.prev
    return to ? ctl.walkTab(to.key, { focus: true }) : undefined
  }
  // n / p in the files tab while it walks: the same walk its bar takes (views/dossier.js)
  if ((key === 'n' || key === 'p') && s.ui.page === FILES_PAGE && s.ui.filesWalk && !s.ui.drawer && !s.ui.pageDetail) {
    const queue = scopedFileQueue(s)   // the files the view shows under its filters
    const to = focusIndex(queue, s.ui.dossierAt) + (key === 'n' ? 1 : -1)
    e.preventDefault()
    return queue[to] ? ctl.dossierWalk(queue[to].id, to) : undefined
  }
  // n / p on the start page in the focus view: the same walk its bar takes
  if ((key === 'n' || key === 'p') && s.ui.page === START_PAGE && !s.ui.drawer && !s.ui.pageDetail
    && homeView(homeChosen(s.model, s.home)) === 'focus') {
    const queue = homeQueue(homeListParts(s.tabs?.tabs ?? [], s.model, { pins: s.home?.pins ?? [] }))
    e.preventDefault()
    // past the last step the focus leads on into the files view where cockpit.focus_to_files says so
    const step = focusStep(queue, s.ui.focusAt, key, !!s.work?.focus_to_files)
    return step?.files ? ctl.openFiles() : step ? ctl.focusWalk(queue[step.to].id, step.to) : undefined
  }
  // j / k in the areas of the start page walk its lines; Enter is the button's own click
  const areas = document.activeElement?.closest?.('#home-areas-list')
  if (areas && (key === 'j' || key === 'k')) {
    const lines = [...areas.querySelectorAll('button.home-area-pick')]
    const at = lines.indexOf(document.activeElement)
    e.preventDefault()
    return lines[Math.min(lines.length - 1, Math.max(0, at + (key === 'j' ? 1 : -1)))]?.focus()
  }
  // u on a point open in Work through with the read marks on: Mark unread, until it is opened again
  if (key === 'u') {
    const open = flowOpenKey(s)
    if (open) {
      e.preventDefault()
      return ctl.flowUnread(open)
    }
  }
  // the row keys act on Work, and on the overview while it shows the rows waiting on you (keyScope)
  const ks = keyScope(s)
  if (!ks) return
  if (key === 'j' || key === 'k') {
    e.preventDefault()
    return moveFocus(key === 'j' ? 1 : -1)
  }
  // a row the filters hide is not there for the keys (scopeRow)
  const focused = scopeRow(s, s.ui.focusKey)
  if (key === 'Enter') {
    const active = document.activeElement
    if (focused && (!active || active === document.body)) {
      e.preventDefault()
      ctl.select(focused.key)
    }
    return
  }
  // a pick on the overview would stand nowhere: no picking there
  if (key === 'x' && focused && !ks.desk) {
    e.preventDefault()
    if (focused.selectable) ctl.togglePick(focused.key)
    return
  }
  if (key.length === 1 && 'avcbw'.includes(key)) {
    e.preventDefault()
    // a held key repeats its keydown: only the first press acts
    const letter = letterShortcut(e)
    if (letter) ctl.letter(focused ?? scopeRow(s, s.ui.selectedKey), letter)
  }
}

// ---------------------------------------------------------------- boot

function Root() {
  return html`<${App} store=${store} ctl=${ctl} />`
}

async function boot() {
  applyTheme(store.get().ui.theme)
  updateLayout()
  let transport
  if (MOCK) {
    const mock = await import('./mock.js')
    transport = mock.createMockTransport({
      lang: params.get('lang') || 'en', offline: params.get('offline') === '1', empty: params.get('empty') === '1',
      auth: params.get('auth') === '0' ? false : undefined, tour: params.get('tour') === '1',
      work: params.get('work'), focusToFiles: params.get('focus_to_files') === '1', filesScope: params.get('files_scope'),
      flow: params.get('flow') !== '0', seen: params.get('seen') === '1', served: params.get('served') === '1', workPage: params.get('work_page') === '1', taskboard: params.get('taskboard') === '1', checkoff: params.get('checkoff') === '1', chat: params.get('chat'),
      buckets: params.get('buckets') === '1',
      views: params.get('views') ? params.get('views').split(',').map(x => x.trim()).filter(Boolean) : null,
    })
  }
  api = createApi(transport)
  render(html`<${Root} />`, document.getElementById('app'))
  window.cockpitBootDone?.()   // boot.js: app.js runs, a failed load no longer reloads the page

  const b = await api.bootstrap()
  if (b.status === 401) {
    store.set(s => ({ ...s, boot: { ...s.boot, status: 'unauthorized' } }))
    return
  }
  if (!b.ok) {
    store.set(s => ({ ...s, boot: { ...s.boot, status: 'error', error: errorText(b.error, T()) } }))
    return
  }
  api.setCsrf(b.data.csrf)
  api.setAccess(b.data.config?.person)    // a person's page sends only what bootstrap names (access.py)
  // their colours follow them from device to device, kept on the server
  const personTheme = b.data.config?.person?.settings?.theme
  if (personTheme) ctl.setTheme(personTheme)
  // the aliases of workplace.workspaces: a tab or a row under an alias stands in its area (areas.js)
  setAreaAliases(b.data.config?.area_aliases)
  setAreaTags(b.data.config?.area_tags)
  setLanguage(b.data.language)
  setControl(b.data.config?.control)
  document.documentElement.lang = language()
  store.set(s => ({ ...s, boot: { status: 'ok', error: null, version: b.data.version, config: b.data.config ?? {}, scratch: b.data.scratch ?? null,
    warnings: Array.isArray(b.data.config_warnings) ? b.data.config_warnings : [] } }))
  if (MOCK) pushNote({ text: T().mockNote, tone: 'info' }, { toast: false })

  // the click origin log (logic.js createUsageLog): only where the server keeps it, never content; a verb a click sent
  // carries the click's place. Sent every USAGE_FLUSH_MS while shown, and when the page goes to the background
  if (b.data.config?.clicks === true) {
    const usage = createUsageLog({ send: events => api.clicks(events) })
    const action = api.action
    api.action = (verb, args) => {
      usage.verb(verb)
      return action(verb, args)
    }
    document.addEventListener('click', e => {
      const control = usageControl(e.target)
      if (control) usage.click({ ...usagePlace(store.get()), area: usageArea(store.get(), e.target), control })
    }, true)
    setInterval(whenShown(document, usage.flush), USAGE_FLUSH_MS)
    document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') usage.flush() })
  }

  // the page view at boot is measured in applyState, once the model and the home settings came
  openStream(api, handlers, onConn, { apply: applyState, fail: failNote })
  api.showing(store.get().ui.page)
  store.subscribe(s => api.showing(s.ui.page))
  // the question being written in another tab of this browser: the same draft with the same id here
  window.addEventListener('storage', e => { if (e.key === ROUND_DRAFT) ctl.roundDraftFrom(e.newValue) })
  document.addEventListener('visibilitychange', () => ctl.roundSeen())

  document.addEventListener('keydown', onKey)
  // durations and "as of" ages move on without new data; a hidden tab skips the ticks and catches up
  // the moment it is in view again
  const tick = whenShown(document, () => store.set(s => ({ ...s, now: Date.now() })))
  setInterval(tick, 15000)
  document.addEventListener('visibilitychange', tick)
  // the return card of the Work through page: only a jump to a tab asks how it went, once the page is in view
  // again return_after_s after it (logic.js flowArm); being shown alone, an app switch, never does. Armed, the
  // return card stands in front
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState !== 'visible') return
    const s = store.get()
    const armed = flowArm(s.ui.flowJump, Date.now(), flowSettings(s).return_after_s)
    if (armed !== s.ui.flowJump) setUi(armed?.armed ? { flowJump: armed, flowAt: null } : { flowJump: armed })
  })
  ctl.loadWorkers()   // for the Workers tab's badge; the tab reads it again when opened
  setInterval(whenShown(document, () => { const g = store.get(); if (g.loading?.pass || g.model?.review?.running) tick() }), 1000)
}

// exported for the components' retry button
ctl.retry = () => window.location.reload()
ctl.reloadPage = () => window.location.reload()
ctl.attentionTabs = () => attentionTabs(store.get().tabs?.tabs)
ctl.startRefusal = startRefusal

boot()
