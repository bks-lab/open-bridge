# The A2A journal: what went in and out

Every `ask`, `request`, `rules` and `get` of this skill writes events into the Bridge's
A2A journal, and so does every agent under `agents/` when it serves a call. The model,
the levels and every event: [`docs/a2a-journal.md`](../../../docs/a2a-journal.md).
This page is the short path for a session.

## The 48-hour question

```bash
skills/a2a/a2a.sh journal list --hours 48                # Overview: one row per exchange
skills/a2a/a2a.sh journal list --hours 48 --peer <id> --json
skills/a2a/a2a.sh journal show <task_id|message_id>      # Exchange view: the chain of one
skills/a2a/a2a.sh journal health --hours 168             # per peer and day
```

`waiting on` says who acts next: `machine`, `peer_human`, `me` or `none`. A row in
`send_failed` or `unknown` waits on `me`: the send broke, its `message_id` is the one
the peer received if anything arrived, so `a2a.sh get <peer> <task_id>` or the broker's
task list can settle it before asking again.

## Say why you ask

`ask` and `request` take `--reason "<issue or task>"`. It is written under `local` in
the journal and never goes over the wire, so the Overview can say what an exchange was
for. The session id comes from the first variable of `a2a.journal.session_env` that is
set.

## Levels

`a2a.journal.level` in `bridge-config.yaml`: `off`, `states` (default), `steps`,
`content`, with overrides per peer under `a2a.journal.peers`. Wording is written only at
`content`, into its own file that stays on the machine. A view says "not recorded" for
what a lower level left out; it never shows that as missing.

## Traps

- The journal never raises: a folder it cannot write is said once on stderr
  (`a2a journal: not written ...`) and the send goes on. Check the folder when the
  Overview stays empty.
- `A2A_JOURNAL_DIR` and `A2A_JOURNAL_LEVEL` override the config, for tests and one-off
  runs. A test that forgets to set them writes into the Bridge's own `.bridge/`.
