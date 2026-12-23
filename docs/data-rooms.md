---
summary: "Data rooms: the web addresses where documents are kept for a circle of people, one file each under infra/data-rooms/. The fields, what must never stand in an entry, how a team gets its rooms through an org overlay, the cockpit page that opens them and the list for programs."
type: guide
last_updated: 2026-12-23
related:
  - ../infra/data-rooms/_schema.yaml
  - ../infra/data-rooms/_template.yaml
  - ../scripts/lib/data_rooms.py
  - ../scripts/data-rooms.py
  - bridge-cockpit.md
  - org-overlays.md
  - object-store.md
---

# Data rooms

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
| `skill`, `account_ref`, `repo` | no | what writes into it, the account it runs in, the repository that deploys it |

**Never in an entry:** members, their mail addresses, credentials or a share
link. An entry gives nobody access and hiding one takes nobody's access away:
the room checks its own sign-in, and who may enter is kept where the room is
configured.

## Rooms for a team

An org overlay ships its rooms with `scope: org`; every subscribed Bridge gets
them with the next overlay sync ([`org-overlays.md`](org-overlays.md)). Everybody
who subscribes reads title and address, so a customer's name belongs in neither.
A room only some may know belongs in the overlay of that circle, or in your own
entries. To take a room away set `status: retired` rather than deleting the file.

A Bridge whose open-bridge does not know this family yet refuses the files and
takes them after its update.

## Who reads it

- **The cockpit:** the page Data rooms ([`bridge-cockpit.md`](bridge-cockpit.md#data-rooms)).
- **A program:** `python3 scripts/data-rooms.py list --json` prints
  `{"format": "open-bridge/data-rooms", "version": 1, "rooms": [...], "warnings": [...]}`.
  Exit 1 means an entry was left out, `warnings` names it.

Both only read files of this Bridge. Neither contacts a room, so neither says
whether it answers.
