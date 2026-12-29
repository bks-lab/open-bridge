// SPDX-License-Identifier: MIT
// The check-off block (profile `view: checkoff` on a `kind: command` section), the pure part: its points, the answer
// picked for each, what one click books, and a sentence read as answers ("3 is done, 5 skip"). A point left out is
// booked by nobody and simply stays in the section. The view is views/checkoff.js.

/** The points of the block: every row that offers steps, in order. `suggest` is the step picked beforehand */
export const coPoints = items => (items ?? []).filter(it => it?.row_id && it.actions?.length).map(it => ({
  id: it.row_id, key: it.key ?? null, index: it.index, title: it.title, why: it.detail || '', steps: it.actions.filter(a => !a.text),
  // the step that takes the person's own words instead of a fixed answer
  own: it.actions.find(a => a.text) ?? null, tone: it.tone ?? null, group: it.group ?? null,
  suggest: it.check?.suggest ?? null, facts: it.check?.facts ?? [], record: coRecord(it), ask: it.ask === true }))

/** Where a row's title leads: {kind: 'task' | 'inbox', id} or {kind: 'file', id, file}; null for none */
export function coRecord(it) {
  const m = /^(task|inbox|file):([^/]+)(?:\/(.+))?$/.exec(it?.check?.record ?? '')
  if (m && m[1] === 'file') return m[3] ? { kind: 'file', id: m[2], file: m[3] } : null
  if (m) return { kind: m[1], id: m[2] }
  return it?.task ? { kind: 'task', id: it.task } : null
}

/** The person's own words for a point, '' for none; they stand before any fixed answer */
export const coText = (p, state) => (p.own ? String(state.texts?.[p.id] ?? '').trim() : '')

/** The step picked for a point: the person's, while the row still offers it, else the suggested one */
export const coAnswer = (p, state) => (coText(p, state) ? p.own.id : p.steps.some(a => a.id === state.answers[p.id]) ? state.answers[p.id] : p.suggest)

/** What the picked answer does, in the command's own words; '' while none is picked or it says nothing */
export const coDoes = (p, state) => coSteps(p).find(a => a.id === coAnswer(p, state))?.does ?? ''

/** What the button books: every point that has an answer and is not left out */
export const coPicks = (points, state) => points.filter(p => !state.skip.includes(p.id))
  .map(p => ({ id: p.id, index: p.index, title: p.title, action: coAnswer(p, state), ...(coText(p, state) ? { text: coText(p, state) } : {}) })).filter(x => x.action)

const coSteps = p => [...(p?.steps ?? []), ...(p?.own ? [p.own] : [])]

/** The picks counted by step, in the order the steps stand in: [{label, n}] */
export function coSum(points, picks) {
  // by the word, not the id: the same step may read differently per point ("With Ana", "With Ben")
  const word = new Map(picks.map(x => [x.id, coSteps(points.find(p => p.id === x.id)).find(a => a.id === x.action)?.label]))
  return [...new Set(points.flatMap(p => coSteps(p).map(a => a.label)))]
    .map(label => ({ label, n: [...word.values()].filter(w => w === label).length })).filter(x => x.n)
}

/** Whether a line in a point's chat bar asks something: a question mark, or a first word that asks or orders a look.
 *  Anything else is an answer. The view shows which it took and turns it round in one click */
export function coAsks(text, words) {
  const s = String(text ?? '').trim()
  const first = /^[\p{L}]+/u.exec(s.toLocaleLowerCase())?.[0] ?? ''
  return s.includes('?') || (first !== '' && words.ask.split(' ').includes(first))
}

const fold = s => String(s ?? '').toLocaleLowerCase().replace(/\s+/g, ' ').trim()

/** A sentence as answers. Numbers name the points, the step's own words or a skip word say what: before it
 *  ("3 and 5 done") or after it ("done: 3, 5"). `words` {skip: [...], to: [...]} come from the text table.
 *  {answers {id: step}, skip [id], n}; n 0: nothing understood, so nothing changes */
export function coParse(text, points, words) {
  const steps = [...new Map(points.flatMap(p => p.steps.map(a => [`${a.id} ${a.label}`, [a.id, a.label]]))).values()]
  const verbs = [...steps.map(([id, label]) => ({ id, w: fold(label) })), ...words.skip.map(w => ({ id: null, w: fold(w) }))]
    .sort((a, b) => b.w.length - a.w.length)
  const to = new Set(words.to.map(fold))
  const out = { answers: {}, skip: [], n: 0 }
  const isWord = ch => ch !== undefined && /[\p{L}\p{N}]/u.test(ch)
  for (const part of fold(text).split(/[;.!\n]/)) {
    const tokens = []
    for (let i = 0; i < part.length;) {
      const num = /^\d+/.exec(part.slice(i))
      const verb = isWord(part[i - 1]) ? null : verbs.find(v => part.startsWith(v.w, i) && !isWord(part[i + v.w.length]))
      if (verb) { tokens.push({ verb }); i += verb.w.length } else if (num) { tokens.push({ n: Number(num[0]) }); i += num[0].length } else {
        const word = /^[\p{L}]+/u.exec(part.slice(i))?.[0]
        if (word && to.has(word) || part[i] === '-') tokens.push({ to: true })
        i += word?.length || 1
      }
    }
    let nums = []
    let range = false
    let last = null
    const give = (verb, list) => {
      for (const n of list) {
        const p = points[n - 1]
        if (!p || (verb.id && !p.steps.some(a => a.id === verb.id))) continue
        out.skip = out.skip.filter(id => id !== p.id)
        if (verb.id) out.answers[p.id] = verb.id
        else { delete out.answers[p.id]; out.skip.push(p.id) }
      }
    }
    // the words lead when the first of them stands before the first number
    const lead = tokens.findIndex(x => x.verb) < tokens.findIndex(x => x.n) && tokens.some(x => x.verb)
    for (const x of tokens) {
      if (x.to) { range = nums.length > 0; continue }
      if (x.n !== undefined) {
        const from = range ? nums.at(-1) + 1 : x.n
        for (let k = from; k <= Math.min(x.n, points.length); k++) nums.push(k)
        range = false
        continue
      }
      give(lead ? last ?? x.verb : x.verb, nums)
      nums = []
      last = x.verb
    }
    if (lead && last) give(last, nums)
  }
  out.n = Object.keys(out.answers).length + out.skip.length
  return out
}
