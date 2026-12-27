// SPDX-License-Identifier: MIT
// Tests of the stations of the start page (views/stage.js, views/home.js, logic.js homeCatalog, homeChosen),
// no npm dependencies.
//
//   node --test scripts/tests/bridge_cockpit_stations.test.mjs
//
// A station, its inspector, its tile and the tab of the same page say one number.
import test from 'node:test'
import assert from 'node:assert/strict'
import { cockpitState, loadCockpit, mount, recorder, settle, waitFor } from './cockpit_render.mjs'

const { html, views, text, logic } = await loadCockpit()
const en = text.TABLES.en
const { BridgeStage, stationOf } = views.stage
const { HomePage } = views.home
const { SettingsPage } = views.settings
const { tabBadgeOf } = views.nav

const NOW = new Date(2026, 9, 9, 12, 0, 0).getTime()
const MIN = 60000

const tab = (ref, state, over = {}) => ({ ref, name: `tab ${ref}`, workspace: 'Demo', state, waiting: false, since_ms: NOW - 5 * MIN, ...over })
const TABS = [tab('a', 'working'), tab('b', 'working'), tab('c', 'needs-you', { waiting: true, workspace: 'ACME' }),
  tab('d', 'waiting', { idle: true }), tab('e', 'working', { workspace: 'ACME' }), tab('z', 'shell'),
  tab('k', 'working', { is_control: true })]

const sec = (id, over = {}) => ({ id, kind: 'command', title: id, status: 'ok', items: [], weight: 0, bad: 0, total: 0, count: 0, ...over })
const page = (id, title, over = {}) => ({ id, title, group: 'main', badge: { kind: 'none' }, sections: [], subs: [], under: null, ...over })

const FINDING = (severity, detail) => ({ state: 'drifted', severity, detail, hint: '' })
const run = (id, severity, over = {}) => ({ id, title: id, host: 'box', state: severity === 'high' ? 'absent' : severity === 'medium' ? 'drifted' : 'in_sync',
  severity: severity ?? 'none', findings: severity ? [FINDING(severity, `${id} says ${severity}`)] : [], retired: false, strip: [], ...over })
// many upkeep rows first, the outages last, as a view sorted by name brings them
const RUNS = [...Array.from({ length: 12 }, (_, i) => run(`tend-${String(i).padStart(2, '0')}`, 'medium')), run('fine', null),
  run('seen', 'high', { acked: { day: '2026-10-08' } }), run('old', 'high', { retired: true }), run('zz-down-1', 'high'), run('zz-down-2', 'high'), run('zz-down-3', 'high')]
const WORKERS = { status: 'ok', data: { runs: RUNS, stats: { in_service: 16 } } }

const OPS = page('ops', 'Operations', { badge: { kind: 'bad', n: 5 }, subs: ['systems', '@workers'], sections: [sec('checks', { bad: 5 })] })
const SYSTEMS = page('systems', 'Systems', { badge: { kind: 'count', n: 2 }, under: 'ops', sections: [sec('s')] })
const BLOCK = page('tidy', 'Tidy', { sections: [sec('daily', { view: 'checkoff' })] })
const WORK = page('work', 'Work', { group: 'work', sections: [sec('tasks', { kind: 'tasks' })] })

function state({ pages = [OPS, SYSTEMS], tabs = TABS, chosen, project = null, over = {}, ui = {} } = {}) {
  const base = cockpitState(NOW)
  const model = { ...base.model, pages, alarms: [{ page_id: 'ops', page_title: 'Operations', section_title: 'checks', count: 5 }],
    counts: { ...base.model.counts, waiting_tabs: 0 }, days: {} }
  const s = { ...base, model, tabs: { tabs, at_ms: NOW }, workers: WORKERS, delegations: { on: false, waiting: 0, rev: 0 },
    ui: { ...base.ui, page: '@start', area: project, ...ui }, ...over }
  const ids = chosen ?? ['c:tabs', 'c:workers', 'p:ops', 'o:stage']
  s.home = { tiles: ids, seen: logic.homeCatalog(model, { projects: true }).map(x => x.id), pins: [] }
  return s
}

const catalogOf = s => logic.homeCatalog(s.model, { projects: !!s.delegations?.on })
const entry = (s, id) => catalogOf(s).find(x => x.id === id)
const station = (s, id, project = null) => stationOf(entry(s, id), s, recorder(), s.home.tiles, project)

/** The bridge with one station looked at: what its inspector shows */
async function inspect(s, label, { project = null, c = recorder() } = {}) {
  const el = mount(html`<${BridgeStage} s=${s} c=${c} catalog=${catalogOf(s)} chosen=${s.home.tiles} project=${project} />`)
  const button = el.$$('button.station').find(b => b.getAttribute('title') === label)
  assert.ok(button, `no station "${label}"`)
  button.click()
  await waitFor(() => el.$('.stage-card.inspect'), { what: 'the inspector' })
  return el
}
const rows = el => el.$$('.stage-card.inspect .inspect-row')
const big = el => el.$('.stage-card.inspect .inspect-big').text()

// ---------------------------------------------------------------- agent tabs

test('agent tabs: the station, its inspector and its tile count the tabs listed; who waits is the small line', async () => {
  const s = state()
  const st = station(s, 'c:tabs')
  assert.equal(st.value, '5')
  assert.equal(st.sub, '1 waiting')
  assert.equal(st.tone, 'warning')
  const el = await inspect(s, en.tabsTitle)
  assert.equal(big(el), '5')
  assert.equal(rows(el).length, 5)
  const quiet = station(state({ tabs: TABS.map(t => ({ ...t, waiting: false })) }), 'c:tabs')
  assert.deepEqual([quiet.value, quiet.sub, quiet.tone], ['5', '', null])

  const tiles = mount(html`<${HomePage} s=${state({ chosen: ['c:tabs', 'o:classic'] })} c=${recorder()} />`)
  const tile = tiles.$$('.ktile').find(x => x.text().includes(en.tabsTitle))
  assert.equal(tile.$('.ktile-big').text(), '5')
  assert.match(tile.text(), /1 waiting/)
  assert.match(tile.getAttribute('class'), /tk-warning/)
})

test('agent tabs: the project filter holds for the station and its inspector alike', async () => {
  const s = state({ chosen: ['c:tabs', 'o:project', 'o:stage'], project: 'ACME' })
  assert.equal(station(s, 'c:tabs', 'ACME').value, '2')
  const el = await inspect(s, en.tabsTitle, { project: 'ACME' })
  assert.equal(big(el), '2')
  assert.equal(rows(el).length, 2)
  // the option off: the project filters neither
  const off = state({ chosen: ['c:tabs', 'o:stage'], project: 'ACME' })
  assert.equal(station(off, 'c:tabs', 'ACME').value, '5')
  assert.equal(big(await inspect(off, en.tabsTitle, { project: 'ACME' })), '5')
})

// ---------------------------------------------------------------- a folder page

test('a folder page: the station, its inspector, its tile and Quick access carry the badge of its tab', async () => {
  const s = state()
  assert.deepEqual(tabBadgeOf(s, OPS), { kind: 'bad', n: 8 })
  const st = station(s, 'p:ops')
  assert.equal(st.value, '8')
  assert.equal(st.tone, 'danger')
  // the small line names every part of the number, not the page's own alone
  assert.match(st.sub, /checks 5/)
  assert.match(st.sub, new RegExp(`${en.workersTab}.*3`))
  const el = await inspect(s, 'Operations')
  assert.equal(big(el), '8')
  assert.ok(rows(el).some(r => r.text().includes(en.workersTab) && r.text().includes(en.folderOutages(3))), 'the outages under it are named')

  const tiles = mount(html`<${HomePage} s=${state({ chosen: ['p:ops', 'o:classic'] })} c=${recorder()} />`)
  assert.equal(tiles.$$('.ktile').find(x => x.text().includes('Operations')).$('.ktile-big').text(), '8')
  const quick = mount(html`<${HomePage} s=${state({ chosen: ['s:starts', 'o:classic'] })} c=${recorder()} />`)
  assert.equal(quick.$$('.home-start').find(x => x.text().includes('Operations')).$('.pbadge .mono').text(), '8')
})

test('a folder page: a project filter never hides a finding, and no trend compares two different numbers', () => {
  const s = state({ chosen: ['p:ops', 'o:project', 'o:trend', 'o:stage'], project: 'ACME' })
  assert.equal(station(s, 'p:ops', 'ACME').value, '8')
  const calm = page('ops', 'Operations', { badge: { kind: 'count', n: 4 }, subs: ['systems', '@workers'] })
  const t = state({ pages: [calm, SYSTEMS], chosen: ['p:ops', 'o:trend', 'o:stage'] })
  t.model.days = { counts: { 'p:ops': { before: 4, date: '2026-10-08' } } }
  const st = station(t, 'p:ops')
  assert.equal(st.value, '3')
  assert.doesNotMatch(st.sub, /yesterday/)
})

// ---------------------------------------------------------------- background jobs

test('background jobs: the inspector lists outages before upkeep, red only an outage, seen and retired not at all', async () => {
  const el = await inspect(state(), en.workersTab)
  const list = rows(el)
  assert.deepEqual(list.map(r => r.$('.stage-row-title').text()).slice(0, 5), ['zz-down-1', 'zz-down-2', 'zz-down-3', 'tend-00', 'tend-01'])
  assert.deepEqual(list.map(r => /tk-danger/.test(r.$('.stage-dot').getAttribute('class'))).slice(0, 5), [true, true, true, false, false])
  assert.ok(!list.some(r => /^(seen|old|fine)$/.test(r.$('.stage-row-title').text())))
})

test('background jobs: a row says its worst finding, and its colour follows the severity, not the state', async () => {
  const two = run('two', 'high', { findings: [FINDING('medium', 'the small thing'), FINDING('high', 'the big thing')] })
  const stopped = run('tended', 'medium', { state: 'stopped' })
  const el = await inspect(state({ over: { workers: { status: 'ok', data: { runs: [stopped, two], stats: { in_service: 2 } } } } }), en.workersTab)
  assert.match(rows(el)[0].text(), /the big thing/)
  assert.doesNotMatch(rows(el)[1].$('.stage-dot').getAttribute('class'), /tk-danger/)
})

// ---------------------------------------------------------------- the page Projects

const ON = { delegations: { on: true, waiting: 2, rev: 1 } }
const PROJECTS = { status: 'ok', error: null, data: { sources: { inbox: true }, seen: [], questions: [{ key: 'q1', card: 'tasks/guide' }],
  cards: [{ key: 'tasks/guide', title: 'The guide', asks: 1, tab_asks: false, parts: [] }, { key: 'tasks/app', title: 'The app', asks: 0, tab_asks: true, parts: [] },
    { key: 'tasks/quiet', title: 'Quiet one', asks: 0, tab_asks: false, parts: [] }] } }

test('Projects: offered as a station only while there are projects, and off until chosen', () => {
  const model = state().model
  assert.ok(!logic.homeCatalog(model).some(x => x.id === 'c:projects'))
  assert.ok(logic.homeCatalog(model, { projects: true }).some(x => x.id === 'c:projects'))
  assert.ok(!logic.homeChosen(model, null).includes('c:projects'))
  // a saved choice keeps it while the projects are away, so it is there again with them
  const seen = logic.homeCatalog(model, { projects: true }).map(x => x.id)
  assert.deepEqual(logic.homeChosen(model, { tiles: ['c:projects', 'c:tabs'], seen }), ['c:projects', 'c:tabs'])
})

test('Projects: the station says what waits for you; its inspector names the projects and opens the page', async () => {
  const s = state({ chosen: ['c:projects', 'o:stage'], over: { ...ON, projects: PROJECTS } })
  const st = station(s, 'c:projects')
  assert.deepEqual([st.label, st.value, st.sub, st.tone], [en.delegations.tab, '2', en.delegations.waiting(2), 'warning'])
  const c = recorder()
  const el = await inspect(s, en.delegations.tab, { c })
  await settle()
  assert.equal(big(el), '2')
  assert.deepEqual(rows(el).map(r => r.$('.stage-row-title').text()), ['The guide', 'The app'])
  assert.ok(c.calls.some(x => x[0] === 'loadDelegations'), 'the list is read when the inspector opens')
  el.button(en.home.openPage(en.delegations.tab)).click()
  assert.deepEqual(c.calls.at(-1), ['setPage', '@delegations'])
})

test('Projects: the start page and Settings draw the chosen station, and nothing while the projects are away', () => {
  const stage = s => mount(html`<${HomePage} s=${s} c=${recorder()} />`).$$('button.station').map(b => b.getAttribute('title'))
  const chosen = ['c:projects', 'c:tabs', 'o:stage']
  assert.ok(stage(state({ chosen, over: ON })).includes(en.delegations.tab))
  assert.ok(!stage(state({ chosen })).includes(en.delegations.tab))
  for (const view of ['o:classic', 'o:list']) {
    const el = mount(html`<${HomePage} s=${state({ chosen: ['c:projects', view], over: ON })} c=${recorder()} />`)
    assert.match(el.text(), new RegExp(en.delegations.tab), view)
  }
  const settings = over => mount(html`<${SettingsPage} s=${state({ chosen, over, ui: { page: '@settings', settingsSection: 'start' } })} c=${recorder()} />`)
    .$$('.st-name').map(x => x.text())
  assert.ok(settings(ON).includes(en.delegations.tab))
  assert.ok(settings({}).includes(en.tabsTitle))
  assert.ok(!settings({}).includes(en.delegations.tab))
})

// ---------------------------------------------------------------- without the work tab

test('without the work tab the default names the page with the check-off block, never the page with the tasks', () => {
  const model = { pages: [WORK, BLOCK] }
  assert.ok(logic.homeChosen(model, null).includes('p:work'))
  const off = logic.homeChosen(model, null, { workTab: false })
  assert.ok(off.includes('p:tidy'))
  assert.ok(!off.includes('p:work'))
  // no such page: no station instead
  assert.ok(!logic.homeChosen({ pages: [WORK] }, null, { workTab: false }).some(x => x.startsWith('p:')))
  // a choice made stays as it is
  const seen = logic.homeCatalog(model).map(x => x.id)
  assert.deepEqual(logic.homeChosen(model, { tiles: ['p:work'], seen }, { workTab: false }), ['p:work'])
})

test('without the work tab the start page and Settings agree on that default', () => {
  const s = { ...state({ pages: [WORK, BLOCK], over: { work: { tab: false } } }), home: { tiles: null, seen: null, pins: [] } }
  const titles = mount(html`<${HomePage} s=${s} c=${recorder()} />`).$$('button.station').map(b => b.getAttribute('title'))
  assert.ok(titles.includes('Tidy') && !titles.includes('Work'), titles.join())
  const list = mount(html`<${SettingsPage} s=${{ ...s, ui: { ...s.ui, page: '@settings', settingsSection: 'start' } }} c=${recorder()} />`)
  const shown = list.$$('ol.st-list .st-name').map(x => x.text())
  assert.ok(shown.includes('Tidy') && !shown.includes('Work'), shown.join())
})
