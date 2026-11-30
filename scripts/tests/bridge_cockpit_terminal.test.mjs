// SPDX-License-Identifier: MIT
// Tests of Settings, On this machine, Terminal (scripts/web/views/machine.js TerminalCard), no npm dependencies.
//
//   node --test scripts/tests/bridge_cockpit_terminal.test.mjs
//
// Which terminal driver steers the agent tabs on this computer: the drivers this Bridge has (workplace.py drivers),
// none, the one in effect pressed; a pick goes to the server (terminal_choose), Use the config gives the config back.
import test from 'node:test'
import assert from 'node:assert/strict'
import { cockpitState, loadCockpit, mount, recorder } from './cockpit_render.mjs'

const { html, views, text } = await loadCockpit()
const en = text.TABLES.en
const de = text.TABLES.de
const NOW = new Date(2026, 10, 30, 12, 0, 0).getTime()
const VIEWS = { rev: 0, pages_off: [], sections_off: [], catalog: [] }
const DRIVERS = [{ name: 'cmux', skill: 'cmux' }, { name: 'wezterm', skill: 'wezterm' }]
const terminal = more => ({ drivers: DRIVERS, configured: 'cmux', chosen: null, effective: 'cmux', warnings: [], error: null, ...more })

function page(term) {
  const { SettingsPage } = views.settings
  const c = recorder()
  const s = cockpitState(NOW, { ui: { page: '@settings', settingsSection: 'machine' }, views: VIEWS, terminal: term })
  return { el: mount(html`<${SettingsPage} s=${s} c=${c} />`).$('.settings-body'), c }
}

const card = body => body.$$('.set-card').find(x => x.$('.set-card-name')?.text() === en.terminal.title)

test('Terminal: the drivers of this Bridge and none, the one in effect pressed, a pick goes to the server', () => {
  const { el, c } = page(terminal())
  assert.equal(el.$$('.set-card-name')[0].text(), en.terminal.title)        // first, above the pages
  const box = card(el)
  assert.deepEqual(box.$$('.seg-btn').map(b => b.text()), ['cmux', 'wezterm', en.terminal.none])
  assert.deepEqual(box.$$('.seg-btn.is-on').map(b => b.text()), ['cmux'])
  assert.ok(box.text().includes(en.terminal.fromConfig('cmux')))
  assert.ok(!box.text().includes(en.terminal.back))
  box.$$('.seg-btn').find(b => b.text() === 'wezterm').click()
  assert.deepEqual(c.calls.at(-1), ['terminalChoose', 'wezterm'])
})

test('Terminal: a choice of this machine says so and offers the config back', () => {
  const { el, c } = page(terminal({ chosen: 'wezterm', effective: 'wezterm' }))
  const box = card(el)
  assert.deepEqual(box.$$('.seg-btn.is-on').map(b => b.text()), ['wezterm'])
  assert.ok(box.text().includes(en.terminal.chosen))
  box.$$('button').find(b => b.text() === en.terminal.back).click()
  assert.deepEqual(c.calls.at(-1), ['terminalChoose', 'config'])
  const none = card(page(terminal({ chosen: 'none', effective: 'none' })).el)
  assert.deepEqual(none.$$('.seg-btn.is-on').map(b => b.text()), [en.terminal.none])
})

test('Terminal: a command of its own in the config stands as configured, a pick of it gives the config back', () => {
  const { el, c } = page(terminal({ configured: 'custom', effective: 'custom' }))
  const box = card(el)
  assert.deepEqual(box.$$('.seg-btn').map(b => b.text()), ['cmux', 'wezterm', en.terminal.custom, en.terminal.none])
  assert.deepEqual(box.$$('.seg-btn.is-on').map(b => b.text()), [en.terminal.custom])
  const chosen = page(terminal({ configured: 'custom', chosen: 'cmux', effective: 'cmux' }))
  card(chosen.el).$$('.seg-btn').find(b => b.text() === en.terminal.custom).click()
  assert.deepEqual(chosen.c.calls.at(-1), ['terminalChoose', 'config'])
})

test('Terminal: an unreadable list says why, an older server says to restart, a warning stands under the choice', () => {
  assert.ok(card(page(terminal({ drivers: [], effective: null, error: 'boom' })).el).text().includes(en.terminal.error('boom')))
  assert.ok(card(page(null).el).text().includes(en.terminal.older))
  assert.ok(card(page(terminal({ warnings: ['a note'] })).el).text().includes('a note'))
})

test('Terminal: a choice whose driver is gone says so and can still be given back', () => {
  const { el, c } = page(terminal({ chosen: 'gone', effective: 'cmux' }))
  const box = card(el)
  assert.deepEqual(box.$$('.seg-btn.is-on').map(b => b.text()), ['cmux'])
  assert.ok(box.text().includes(en.terminal.stale('gone')))
  box.$$('button').find(b => b.text() === en.terminal.back).click()
  assert.deepEqual(c.calls.at(-1), ['terminalChoose', 'config'])
})

test('text: every word of Terminal in both languages, without dashes', () => {
  assert.deepEqual(Object.keys(de.terminal).sort(), Object.keys(en.terminal).sort())
  for (const v of Object.values(de.terminal)) {
    const words = typeof v === 'function' ? v('X') : v
    assert.doesNotMatch(words, /[–—]| - /, words)
  }
})
