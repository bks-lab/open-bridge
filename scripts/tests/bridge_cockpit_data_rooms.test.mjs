// SPDX-License-Identifier: MIT
// The Data rooms page (views/data-rooms.js), no npm dependencies.
//
//   node --test scripts/tests/bridge_cockpit_data_rooms.test.mjs
import test from 'node:test'
import assert from 'node:assert/strict'
import { cockpitState, loadCockpit, mount } from './cockpit_render.mjs'

const { html, views, text } = await loadCockpit()
const { DataRoomsPage } = await import(new URL('../web/views/data-rooms.js', import.meta.url).href)
const nav = views.nav
const PAGE = '@data-rooms'
const room = over => ({ id: 'team', title: 'Team pages', summary: 'Internal', url: 'https://pages.example.org/', host: 'pages.example.org',
  audience: 'team', sign_in: ['sso', 'mail-code'], status: 'active', scope: 'org', skill: null, ...over })
const state = data_rooms => cockpitState(Date.parse('2026-12-01T12:00:00Z'), {
  boot: { status: 'ok', error: null, version: '0', config: { data_rooms }, scratch: null }, ui: { page: PAGE } })
const page = s => mount(html`<${DataRoomsPage} s=${s} />`)

test('the tab stands where there is a room or a broken entry, and nowhere else', () => {
  assert.ok(nav.morePages(state({ rooms: [room()], warnings: [] })).has(PAGE))
  assert.ok(nav.pageOrder(state({ rooms: [], warnings: ['x.yaml: broken'] })).includes(PAGE))
  assert.ok(!nav.pageOrder(state({ rooms: [], warnings: [] })).includes(PAGE))
  assert.ok(!nav.pageOrder(state(undefined)).includes(PAGE))
  assert.equal(views.home.pageTitleOf(state({ rooms: [room()], warnings: [] }), PAGE), text.TABLES.en.dataRooms.tab)
})

test('a room is a link into a new tab that hands nothing on', () => {
  const el = page(state({ rooms: [room()], warnings: [] }))
  const a = el.$$('a')[0]
  assert.equal(a.getAttribute('href'), 'https://pages.example.org/')
  assert.equal(a.getAttribute('target'), '_blank')
  assert.equal(a.getAttribute('rel'), 'noopener noreferrer')
  for (const w of ['Team pages', 'Internal', 'pages.example.org', 'company account or code by mail']) assert.ok(el.textContent.includes(w), w)
})

test('a planned room has no link, a broken entry is named', () => {
  const el = page(state({ rooms: [room({ status: 'planned' })], warnings: ['x.yaml: url must be https'] }))
  assert.equal(el.$$('a').length, 0)
  assert.ok(el.textContent.includes('Planned') && el.textContent.includes('x.yaml: url must be https'))
})

test('both languages have the same words', () => {
  const keys = (o, p = '') => Object.entries(o).flatMap(([k, v]) => (v && typeof v === 'object' ? keys(v, `${p}${k}.`) : [`${p}${k}`])).sort()
  assert.deepEqual(keys(text.TABLES.en.dataRooms), keys(text.TABLES.de.dataRooms))
})
