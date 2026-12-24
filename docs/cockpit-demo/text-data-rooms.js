// SPDX-License-Identifier: MIT
// The texts of the Data Rooms page (views/data-rooms.js), taken in by text.js as `dataRooms`.

export const DATA_ROOMS = {
  en: {
    tab: 'Data Rooms', sub: 'A click opens the room in a new tab. Each room asks for its own sign-in.',
    audience: { team: 'Team', customer: 'Customers', project: 'Project', partner: 'Partners', household: 'Family', owner: 'Only you' },
    signIn: { sso: 'company account', 'mail-code': 'code by mail', password: 'password', passkey: 'passkey' },
    signInWith: x => `Sign-in: ${x}`, or: ' or ', planned: 'Planned', opens: x => `Open ${x} in a new tab`,
    leftOut: 'Left out, the entry has an error:', none: 'No data room to show.',
    you: 'Waits on you', nothing: 'Nothing waits on you.', more: 'More', find: 'Search the pages and comments',
    waiting: n => (n === 1 ? '1 waits on you' : `${n} wait on you`), failed: 'Could not be asked',
  },
  de: {
    tab: 'Data Rooms', sub: 'Ein Klick öffnet den Raum in einem neuen Tab. Jeder Raum fragt nach seiner eigenen Anmeldung.',
    audience: { team: 'Team', customer: 'Kunden', project: 'Projekt', partner: 'Partner', household: 'Familie', owner: 'Nur du' },
    signIn: { sso: 'Firmenkonto', 'mail-code': 'Code per Mail', password: 'Passwort', passkey: 'Passkey' },
    signInWith: x => `Anmeldung: ${x}`, or: ' oder ', planned: 'Geplant', opens: x => `${x} in einem neuen Tab öffnen`,
    leftOut: 'Ausgelassen, der Eintrag hat einen Fehler:', none: 'Kein Data Room zu zeigen.',
    you: 'Wartet auf dich', nothing: 'Nichts wartet auf dich.', more: 'Weitere', find: 'Seiten und Kommentare durchsuchen',
    waiting: n => (n === 1 ? '1 wartet auf dich' : `${n} warten auf dich`), failed: 'Ließ sich nicht abfragen',
  },
}
