// SPDX-License-Identifier: MIT
// The cockpit, the area On this machine of the settings: every page of the briefing profile, a sub page under its
// folder, and under each page its sections, each with a switch. Kept on this machine only (views.py, views.json).
// The rules every component keeps stand at the head of components.js.
//
// A section switched off is not collected at all and stands nowhere; a page switched off has no tab and no place in
// its folder; a page whose sections are all off goes the same way. The list is the catalog the last collect sent, so
// what is off still stands here to come back on.

import { html } from '../vendor/htm-preact-3.1.1.module.js'
import { machineTree } from '../logic.js'
import { T } from '../text.js'
import { Btn, Empty } from './parts.js'
import { Segmented } from './detail.js'
// a cycle (settings.js draws MachineSettings): these parts are used only inside render functions
import { Card, Row, Switch } from './settings.js'

// the kinds the briefing page shows itself: off here, the briefing loses them too (briefing_view.BRIEFING_KINDS)
const BRIEFING_KINDS = ['inbox', 'advise', 'tasks']

function PageItem({ p, v, c }) {
  const t = T().machine
  const pagesOff = new Set(v.pages_off ?? [])
  const sectionsOff = new Set(v.sections_off ?? [])
  const heldBy = p.under && pagesOff.has(p.under) ? p.under : null
  const on = !pagesOff.has(p.id) && !heldBy
  const allOff = (p.sections ?? []).length > 0 && p.sections.every(x => sectionsOff.has(x.id))
  const explain = heldBy ? t.heldBy(p.parentTitle ?? heldBy) : !on ? t.pageOff : allOff ? t.allOff : p.under ? t.inFolder(p.parentTitle ?? p.under) : null
  return html`<div class=${`mc-page${p.under ? ' is-child' : ''}`}>
    <${Row} label=${p.title} explain=${explain}>
      <${Switch} on=${on} disabled=${!!heldBy} label=${t.pageLabel(p.title)} onChange=${x => c.viewSwitch('page', p.id, x)} />
    <//>
    ${on ? html`<div class="mc-sections">${(p.sections ?? []).map(x => html`<${Row} key=${x.id} label=${x.title}
        explain=${BRIEFING_KINDS.includes(x.kind) ? t.briefingToo : null}>
      <${Switch} on=${!sectionsOff.has(x.id)} label=${t.sectionLabel(x.title)} onChange=${y => c.viewSwitch('section', x.id, y)} />
    <//>`)}</div>` : null}
  </div>`
}

/** What the config says, in words: a driver's name, none, or a command of its own */
function configWord(configured, t) {
  return configured === 'custom' ? t.configCustom : !configured || configured === 'none' ? t.configNone : configured
}

/** The terminal of this machine (state.terminal, workplace.py drivers): the drivers this Bridge has and none, the one
 *  in effect pressed. A pick is this machine's choice over workplace.driver (verb terminal_choose); a command of its
 *  own in the config stands as As configured, and picking it, like Use the config, gives the config back */
function TerminalCard({ s, c }) {
  const t = T().terminal
  const here = T().machine.here
  const st = s.terminal
  const head = html`<span class="muted small">${here}</span>`
  if (!st) return html`<${Card} title=${t.title} head=${head}><${Empty}>${t.older}<//><//>`
  if (st.error) return html`<${Card} title=${t.title} head=${head}><${Empty}>${t.error(st.error)}<//><//>`
  const names = (st.drivers ?? []).map(d => d.name)
  const custom = st.configured === 'custom'
  const values = [...names.map(n => [n, n]), ...(custom ? [['custom', t.custom]] : []), ['none', t.none]]
  const chosen = st.chosen === 'none' || names.includes(st.chosen) ? st.chosen : null
  // a choice whose driver is gone: the config applies, but the choice comes back with the driver, so it can be cleared
  const stale = st.chosen && !chosen ? st.chosen : null
  const current = chosen ?? (custom ? 'custom' : st.effective ?? 'none')
  const pick = v => c.terminalChoose(v === 'custom' ? 'config' : v)
  return html`<${Card} title=${t.title} intro=${t.intro} head=${head}>
    <${Row} label=${t.label} explain=${chosen ? t.chosen : stale ? t.stale(stale) : t.fromConfig(configWord(st.configured, t))}>
      <${Segmented} label=${t.label} current=${current} values=${values} onPick=${pick} />
    <//>
    ${chosen || stale ? html`<${Row} label=${t.backLabel} explain=${t.backExplain(configWord(st.configured, t))}>
      <${Btn} size="sm" variant="secondary" onClick=${() => c.terminalChoose('config')}>${t.back}<//>
    <//>` : null}
    ${(st.warnings ?? []).map(w => html`<p class="muted small" key=${w}>${w}</p>`)}
  <//>`
}

/** The area On this machine of the settings page: the terminal, then the pages and sections */
export function MachineSettings({ s, c }) {
  const t = T().machine
  const v = s.views
  const pages = machineTree(v?.catalog)
  return html`<${TerminalCard} s=${s} c=${c} />
  <${Card} title=${t.title} intro=${t.intro} head=${html`<span class="muted small">${t.here}</span>`}>
    ${!v ? html`<${Empty}>${t.older}<//>` : !pages.length ? html`<${Empty}>${t.none}<//>`
      : pages.map(p => html`<${PageItem} key=${p.id} p=${p} v=${v} c=${c} />`)}
  <//>`
}
