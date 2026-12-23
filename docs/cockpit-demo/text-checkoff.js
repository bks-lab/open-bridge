// SPDX-License-Identifier: MIT
// UI texts of the check-off block (views/checkoff.js, rules/language-policy.md section 3): the `checkoff` part of both
// tables, side by side under identical keys. Keys and comments are English; only the values of `de` are German.

export const CHECKOFF = {
  en: {
    hint: 'Every point has a suggested answer. Click another one where it does not fit, then book them all at once.',
    hintSome: 'Where a suggestion fits, its answer is already picked. The other points stay open until you pick one yourself.',
    hintNone: 'Pick an answer for each point, then book them all at once. A point without an answer stays open.',
    answers: title => `Answer for: ${title}`,
    more: 'Details', record: 'Record', back: 'Back to the block', theme: 'Record',
    recordLoading: 'Reading the record …', recordFailed: 'The record could not be read.',
    skip: 'Leave out', unskip: 'Take it now', skipTitle: 'Not now: the point stays open and is not booked',
    book: (n, all) => (all ? `Fine, book all ${n}` : `Fine, book ${n}`), booking: (n, of) => `Booking ${n} of ${of} …`, goesOn: 'You can leave this page, the booking goes on.',
    nothing: 'Nothing to book',
    left: n => `${n} left out`, open: n => `${n} without an answer`,
    say: 'or write: 3 is done, 5 leave out', sayLabel: 'Answer in words', apply: 'Apply',
    own: 'Write here: a question, or what should happen', send: 'Send', toAsk: 'Ask it instead', toAnswer: 'Take it as my answer', ownOff: 'Take back', understood: 'Understood as', bigChat: 'Open in the chat',
    said: n => `Understood: ${n} ${n === 1 ? 'point' : 'points'} changed. Nothing is booked yet.`,
    unsaid: 'Not understood. Name the number and the answer, like: 3 is done, 5 leave out.',
    booked: n => `${n} ${n === 1 ? 'point' : 'points'} booked`, failed: n => `${n} not booked, still in the list`, undo: 'Take back',
    words: { skip: ['leave out', 'skip', 'left out'], to: ['to'],
      ask: 'what why who when where how which is are does did has have can could should show check look find explain summarize' },
  },
  de: {
    hint: 'Zu jedem Punkt steht ein Vorschlag. Passt einer nicht, klick auf eine andere Antwort und buch dann alles auf einmal.',
    hintSome: 'Wo ein Vorschlag passt, ist die Antwort schon gewählt. Die anderen Punkte bleiben offen, bis du selbst eine wählst.',
    hintNone: 'Wähl zu jedem Punkt eine Antwort und buch dann alles auf einmal. Ein Punkt ohne Antwort bleibt offen.',
    answers: title => `Antwort für: ${title}`,
    more: 'Details', record: 'Akte', back: 'Zurück zum Block', theme: 'Akte',
    recordLoading: 'Die Akte wird gelesen …', recordFailed: 'Die Akte ließ sich nicht lesen.',
    skip: 'Auslassen', unskip: 'Doch jetzt', skipTitle: 'Gerade nicht: Der Punkt bleibt offen und wird nicht gebucht',
    book: (n, all) => (all ? `Passt, alle ${n} buchen` : `Passt, ${n} buchen`), booking: (n, of) => `Buche ${n} von ${of} …`, goesOn: 'Du kannst die Seite wechseln, es läuft weiter.',
    nothing: 'Nichts zu buchen',
    left: n => `${n} ausgelassen`, open: n => `${n} ohne Antwort`,
    say: 'oder schreib: 3 ist erledigt, 5 auslassen', sayLabel: 'Antwort in Worten', apply: 'Übernehmen',
    own: 'Schreib hier: eine Frage, oder was passieren soll', send: 'Senden', toAsk: 'Lieber als Frage stellen', toAnswer: 'Als meine Antwort nehmen', ownOff: 'Zurücknehmen', understood: 'So verstanden', bigChat: 'Im Chat öffnen',
    said: n => `Verstanden: ${n} ${n === 1 ? 'Punkt' : 'Punkte'} geändert. Gebucht ist noch nichts.`,
    unsaid: 'Nicht verstanden. Nenn die Nummer und die Antwort, zum Beispiel: 3 ist erledigt, 5 auslassen.',
    booked: n => `${n} ${n === 1 ? 'Punkt' : 'Punkte'} gebucht`, failed: n => `${n} nicht gebucht, noch in der Liste`, undo: 'Zurücknehmen',
    words: { skip: ['auslassen', 'überspringen', 'ausgelassen'], to: ['bis'],
      ask: 'was warum wieso weshalb wer wen wem wann wo wie welche welcher welches worum woran wofür gibt kannst können soll sollen muss müssen zeig prüf prüfe schau such suche erklär erkläre fass' },
  },
}
