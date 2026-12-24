---
summary: "Data rooms: the web addresses where documents are kept for a circle of people, one file each under infra/data-rooms/. The fields, what must never stand in an entry, how a team gets its rooms through an org overlay, the cockpit page that opens them and shows what is open in them, the list for programs and the catalog file for a desktop app."
type: guide
last_updated: 2026-12-24
related:
  - ../infra/data-rooms/_schema.yaml
  - ../infra/data-rooms/_template.yaml
  - ../scripts/lib/data_rooms.py
  - ../scripts/data-rooms.py
  - bridge-cockpit.md
  - org-overlays.md
  - object-store.md
---

# Data Rooms

A data room is a web address where documents and pages are kept for a circle of
people, behind its own sign-in: the team's pages, a room for customers, a
project's papers, the family's. One file under `infra/data-rooms/` per room makes
it known to the Bridge, so the cockpit can lead there.

It is not an object store. [`infra/object-stores/`](object-store.md) says where a
program reads and writes bytes through `object://`; a data room is a place a
person opens in a browser.

## An entry

```bash
cp infra/data-rooms/_template.yaml infra/data-rooms/<name>.yaml
python3 scripts/data-rooms.py list
```

| Field | Needed | What it says |
|---|---|---|
| `name` | yes | slug, equal to the filename |
| `scope` | yes | `user` or `private` for your own, `org` when an overlay ships it |
| `title`, `summary` | title | what the tile shows |
| `url` | yes | https, without a user name, query or fragment |
| `audience` | yes | `team`, `customer`, `project`, `partner`, `household`, `owner` |
| `sign_in` | no | `sso`, `mail-code`, `password`, `passkey` |
| `status` | no | `active` (default), `planned` (shown without a link), `retired` (not shown) |
| `items` | no | how the cockpit asks what is open in it, see [below](#what-is-open-in-a-room) |
| `skill`, `account_ref`, `repo` | no | what writes into it, the account it runs in, the repository that deploys it |

**Never in an entry:** members, their mail addresses, credentials or a share
link. An entry gives nobody access and hiding one takes nobody's access away:
the room checks its own sign-in, and who may enter is kept where the room is
configured.

## What is open in a room

A room with `items` is asked, and the cockpit's page Data Rooms shows what it answers: comments,
new pages, requests, with the steps the room offers.

```yaml
skill: example-room
items:
  api: "https://data.example.org/v1"
  auth: "keychain://example-room"    # or a word the skill knows, such as sso
```

`items.skill` names another skill than the room's. `auth` says how to sign in, never the secret itself.
The cockpit runs the skill's own script and nothing else:

```bash
python3 skills/<skill>/scripts/cockpit_items.py --base <api> --view <url> --auth <auth>
python3 skills/<skill>/scripts/cockpit_items.py --base ... --view ... --auth ... --act <id> <action>
```

The first call prints rows as a `command` section does ([briefings.md](briefings.md)): `id`, `title`,
`detail`, `url`, `at`, `group` (the heading it stands under), `actions`, and `tone`. `warn` or `bad` means
**this waits on you**: it stands first and counts on the tab. What waits on somebody else, or is only new,
carries no tone, else the number says nothing. The second call runs one step of one row.

The answer is kept three minutes. A room without `items`, one that is not `active` and one whose skill this
Bridge does not have stay plain tiles and are never contacted. An open-bridge from before this field refuses
an entry that carries it, so update before an overlay ships it.

## Rooms for a team

An org overlay ships its rooms with `scope: org`; every subscribed Bridge gets
them with the next overlay sync ([`org-overlays.md`](org-overlays.md)). Everybody
who subscribes reads title and address, so a customer's name belongs in neither.
A room only some may know belongs in the overlay of that circle, or in your own
entries. To take a room away set `status: retired` rather than deleting the file.

A Bridge whose open-bridge does not know this family yet refuses the files and
takes them after its update.

## Who reads it

- **The cockpit:** the page Data Rooms ([`bridge-cockpit.md`](bridge-cockpit.md#data-rooms)).
- **A program:** `python3 scripts/data-rooms.py list --json` prints
  `{"format": "open-bridge/data-rooms", "version": 1, "rooms": [...], "warnings": [...]}`.
  Exit 1 means an entry was left out, `warnings` names it.

- **A desktop app:** the file `.bridge/desktop/catalog.json`, below.

The list and the catalog only read files of this Bridge. Only the cockpit contacts a
room, and only one with `items`.

## The catalog for a desktop app

An app that shows the rooms in a menu cannot run a script each time the menu
opens. It reads one generated file instead, `.bridge/desktop/catalog.json`:

```json
{
  "format": "open-bridge/desktop-catalog",
  "version": 1,
  "data_rooms": [
    {"id": "team", "title": "Team pages", "summary": null, "url": "https://pages.example.org"}
  ]
}
```

- **Only what a click may open:** entries with `status: active`, by title.
  `summary` may be `null`. A planned, retired or faulty entry is not in it.
- **For the reader:** another `format` or a higher `version` means do not use the
  file. Ignore keys you do not know, more lists may join `data_rooms`. Check
  again that an address is https before opening it. No file means no rooms.
- **Generated:** git-ignored, never edited by hand, replaced in one step and only
  when the rooms changed. It holds no time, so its age says nothing.

It is brought in line when the cockpit page loads, after an overlay `add`,
`sync`, `apply` or `remove`, and by the pre-commit hook when a room is committed
on a `user/*` branch. After an edit without any of these:

```bash
python3 scripts/data-rooms.py catalog
```
