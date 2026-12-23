// SPDX-License-Identifier: MIT
// The texts of the Data rooms page (views/data-rooms.js), taken in by text.js as `dataRooms`.

export const DATA_ROOMS = {
  en: {
    tab: 'Data rooms', sub: 'A click opens the room in a new tab. Each room asks for its own sign-in.',
    audience: { team: 'Team', customer: 'Customers', project: 'Project', partner: 'Partners', household: 'Family', owner: 'Only you' },
    signIn: { sso: 'company account', 'mail-code': 'code by mail', password: 'password', passkey: 'passkey' },
    signInWith: x => `Sign-in: ${x}`, or: ' or ', planned: 'Planned', opens: x => `Open ${x} in a new tab`,
    leftOut: 'Left out, the entry has an error:', none: 'No data room to show.',
  },
  de: {
    tab: 'Datenräume', sub: 'Ein Klick öffnet den Raum in einem neuen Tab. Jeder Raum fragt nach seiner eigenen Anmeldung.',
    audience: { team: 'Team', customer: 'Kunden', project: 'Projekt', partner: 'Partner', household: 'Familie', owner: 'Nur du' },
    signIn: { sso: 'Firmenkonto', 'mail-code': 'Code per Mail', password: 'Passwort', passkey: 'Passkey' },
    signInWith: x => `Anmeldung: ${x}`, or: ' oder ', planned: 'Geplant', opens: x => `${x} in einem neuen Tab öffnen`,
    leftOut: 'Ausgelassen, der Eintrag hat einen Fehler:', none: 'Kein Datenraum zu zeigen.',
  },
}
