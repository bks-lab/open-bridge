---
summary: "The A2A journal: the record of A2A traffic each Bridge keeps, one event per line without wording, written before a send and by the agent runtime on receipt. Detail levels per owner and peer, the event list, the one query (Overview, Exchange view, Health) and the cockpit tab that draws it."
type: guide
last_updated: 2026-12-23
related:
  - ../skills/a2a/scripts/a2a_journal.py
  - ../skills/a2a/scripts/a2a.py
  - ../skills/a2a/tests/test_a2a_journal.py
  - ../agents/_runtime/journal.py
  - ../agents/tests/test_journal.py
  - ../scripts/lib/bridge_cockpit/a2a_traffic.py
  - ../scripts/web/views/a2a.js
  - bridge-cockpit.md
  - ../skills/a2a/references/journal.md
---

# The A2A journal

What did this Bridge send to which peer in the last 48 hours, what came back, and what
still waits on whom? Before the journal, nobody wrote that down at the moment of
sending: a sender could ask a broker afterwards, for as long as the broker kept the
task, and a send that broke on the way left no id to look up. The journal is the
answer on every Bridge, with a broker or without one.

## What it is

- **One event per line**, JSON, append only, in monthly files:
  `.bridge/a2a-journal/events-YYYY-MM.jsonl`. `.bridge/` is local state and gitignored.
- **Keyed by the A2A ids**: `message_id` (the client makes it, so it exists before the
  request leaves), `task_id` (the server's, from the first answer on), `context_id`
  (the conversation) and `trace_id` from the W3C `traceparent` header the sender adds.
- **No wording.** A question or an answer is written only at level `content`, and then
  into its own file `content-YYYY-MM.jsonl`. It never leaves the machine and never goes
  into git.
- **Written by the scripts, not by hooks.** `skills/a2a/scripts/a2a.py` writes the
  outbound side, `agents/_runtime` the inbound side, so Codex, Copilot, a cron job and
  Claude Code all leave the same trace.
- **A journal failure never breaks a send.** A write that fails is said once on stderr;
  the send or the answer goes on unchanged.

## Terms

| Term | Meaning | Key |
|---|---|---|
| event | one line: something happened to an exchange at one moment | none |
| exchange | one A2A task, or one message until a task id is known; one Overview row | `task_id`, `message_id` |
| conversation | the exchanges that belong together | `context_id` |
| chain | the path of one exchange, drawn in the Exchange view | `trace_id` |
| hop | one leg from Bridge to Bridge | `task_id` per leg |
| step | work inside one Bridge: a model run, an approval, a wait | level `steps` |
| waiting on | who acts next: `machine`, `peer_human`, `me`, or `none` | derived |

## Detail levels

Two settings per owner, both overridable per peer. Levels build on each other.

| `a2a.journal.level` | Records |
|---|---|
| `off` | nothing |
| `states` (default) | every state of an exchange: written before send, accepted, failed, each A2A state, received, refused, approvals |
| `steps` | plus each model run with duration, model and tokens (when the backend reports them) |
| `content` | plus the wording, in the separate content file, on this machine only |

`a2a.journal.share` (`none` default, `states`, `steps`) says what a peer may get back
about its own exchanges. It is read and shown today; nothing goes over the wire because
of it yet (see Later stages). There is no share level `content`.

**Every line names the level in force when it was written.** That is what lets a view
say "not recorded" (my level was `states`, so there are no steps) instead of showing a
gap that looks like "did not happen".

```yaml
# bridge-config.yaml
a2a:
  journal:
    level: states          # off | states | steps | content (what I record)
    share: none            # none | states | steps (what peers may get back, never content)
    keep_days:             # per level; a number applies to all three
      states: 90
      steps: 30
      content: 7
    peers:                 # overrides per peer id
      test-peer: {level: content}
    # dir: .bridge/a2a-journal   # where the files go, relative to the Bridge root
    # session_env: [A2A_SESSION_ID, BRIDGE_SESSION_ID, CLAUDE_CODE_SESSION_ID, CLAUDE_SESSION_ID, CODEX_SESSION_ID]
```

`A2A_JOURNAL_DIR` and `A2A_JOURNAL_LEVEL` in the environment override `dir` and `level`
(the agent runtime's tests use them). Lines older than their level's `keep_days` are
pruned once a day on the first write, or by `a2a_journal.py prune`. A month file past
the longest `keep_days` of its file goes whole; otherwise single lines go.

Every append and every prune hold a lock (`.lock` in the journal folder, `flock`), so a
line written during a prune is never lost, and each line goes out in one `os.write` on an
append-only descriptor, so lines of two writers never interleave. String fields are
capped at 200 characters, the wording in the content file at 20000 (`truncated: true`).
In the agent runtime the writes go through a queue to one writer thread, so no request
waits for the disk, and the daily prune runs there too. A config block of the wrong
shape (a list where a mapping belongs) degrades to the defaults with a warning.

## Events

| Event | Side | Level | Written when |
|---|---|---|---|
| `prepared` | out | states | before the request leaves: `message_id`, `trace_id`, `kind`, no `task_id` yet |
| `accepted` | out | states | the peer answered with a task id and a first state |
| `send_failed` | out | states | the send broke or was refused; `error` is a class: `ssl_eof`, `ssl`, `timeout`, `dns`, `connection_refused`, `connection_reset`, `network`, `refused` (401/403), `http_<status>`, `rpc_<code>` |
| `poll_failed` | out | states | reading the task again (a poll, `get`) broke or was refused after it was accepted, with the same error classes; the row then waits on `me` |
| `state` | both | states | an A2A state changed (a poll, `get`, or the runtime's own update) |
| `received` | in | states | a message reached an agent of this Bridge |
| `refused` | in | states | refused, before any work except `topic`; `cause`: `auth`, `busy`, `empty`, `too_long`, `requests_off`, `no_folder`, or `topic` (the model answered with the instance's fixed refusal sentence, `refusal_marker` in agent.yaml; written after the turn, the task itself completes with that sentence). A refusal at the auth edge has no A2A id: it carries a `ref` of its own, and at most one such line per source and minute is written, with `count` the refusals it stands for |
| `approval_requested`, `approval_decided` | in | states | an answer or a topic waits for the owner, and the decision (`verdict`, `auto`) |
| `turn_started`, `turn_finished` | in | steps | a model run: `turn`, `model`, `outcome`, `duration_ms`, `tokens` when reported |
| `seen`, `step` | both | states, steps | reserved for the next writers |

At level `content` the question goes into the content file when it is sent or received, and the
answer when the exchange ends (`accepted` or `state` completed on the sender, the final `state` in
the agent).

**Wording never reaches the events file.** A request's `subject` is the sender's own
words, so it is written only at level `content`, into the content file, next to the text.

**Peer names.** A declared peer is named by its id. A URL given instead of a peer is
named by its `host[:port]` only, never the URL: userinfo, path and query can carry a
credential. Per-peer overrides and the cockpit's peer filter take the same name.

Two fields stay local and sit under `local`: `session` (the first variable of
`session_env` that is set) and `reason` (`a2a.sh ask ... --reason "issue#12"`). Neither
goes over the wire. An inbound event also names the `agent` instance that served it.

```json
{"v":1,"ts":"2026-11-30T09:12:04.120Z","level":"states","event":"prepared","direction":"out","peer":"peer-b","message_id":"msg-demo-7f3a","task_id":null,"context_id":null,"trace_id":"4bf92f3577b34da6a3ce929d0e0e4736","state":null,"kind":"question","local":{"session":"sess-demo-04","reason":"issue#000"}}
{"v":1,"ts":"2026-11-30T09:12:04.530Z","level":"states","event":"accepted","direction":"out","peer":"peer-b","message_id":"msg-demo-7f3a","task_id":"tsk-demo-0007","context_id":"ctx-demo-21","trace_id":"4bf92f3577b34da6a3ce929d0e0e4736","state":"working"}
```

### Write before send

`a2a.py` writes `prepared` with its own `message_id` first and only then sends. A
connection that breaks after the bytes left (an SSL EOF, a timeout) still leaves an
event with the id the peer received, followed by `send_failed`. A process killed in
between leaves `prepared` alone; after two minutes the view calls that exchange
`unknown`, waiting on `me`, never silently missing.

A round, one question to several peers
([rounds.md](../skills/a2a/references/rounds.md)), settles a send that was cut off from
these lines. It finds them by peer and `context_id`, which a `send_failed` at the card
(`stage: card`) therefore carries too. Its own files under `.bridge/a2a-rounds/` hold the
wording whatever the level here is.

## The query

One implementation, three outputs, all with `--json`:

```bash
python3 skills/a2a/scripts/a2a_journal.py list   [--hours 48] [--peer ID] [--json]   # Overview
python3 skills/a2a/scripts/a2a_journal.py show   <task_id|message_id> [--direction in|out] [--json]   # Exchange view
python3 skills/a2a/scripts/a2a_journal.py health [--hours 48] [--peer ID] [--json]   # Health
python3 skills/a2a/scripts/a2a_journal.py log    [--hours 48] [--peer ID] [--direction in|out] [--event NAME] [--q ID-PIECE] [--json]   # Log
python3 skills/a2a/scripts/a2a_journal.py prune
skills/a2a/a2a.sh journal list --json                                                # the same, through the shim
```

- **Overview**: one row per exchange, newest first: direction, peer, kind,
  state, opened, last change, `waiting_on`, `recorded_level`, the ids and the local
  reason. An exchange is chosen by its last event in the window and comes back whole, so
  its kind and opened time stay right when it began before the window. Each row names the tabs it belongs to (`inbound`, `outbound`, `open`,
  `info_only`) and the view counts them, so a renderer only filters. `open` is every
  row still waiting on someone, a failed send included (it waits on me).
- **Exchange view**: the chain of one exchange (`--direction` picks one when an outbound
  and an inbound exchange share a task id; the other is named under `also`), each event with its offset from the
  start, duration, model and tokens. Below the recorded level a gap entry says
  `recorded: false` with why; an outbound exchange always names the peer's steps as not
  recorded, since they come back only through a share level. An open wait closes the
  chain with who it waits on and for how long.
- **Log**: every event as written, newest first, each with the exchange it belongs to (`xid`);
  filters direction, peer, event type and a piece of any id, cut at 500 with the total named.
- **Exchange view, in full**: each step carries every field of its line plus `delta_ms` (time
  since the step before); the exchange carries `total_ms`, `raw` (the exact journal lines, events
  and content lines) and, at level `content`, the question and the answer (`content`, each with
  its length and whether it was truncated). Below that level `content_status` is `not_recorded`.
- **For the cockpit** the library also computes what waits on me (`needs`: approvals first,
  then the oldest, each with its action), the tiles (`kpis`), Health as cards
  (`health_cards`: badges only past a threshold, the exchanges of the last seven days), the
  trace of an exchange as marks on lanes (`trace`), a tone per row, a severity per event and,
  at level content, the start of each question in its row. `log` takes several event types
  (`--event` repeated, `events=a,b` on the endpoint) and counts each type.
- **Health**: per peer and day: out, in, answered, errors, open, median accept time
  (`prepared` to `accepted`), median model run, tokens, the levels recorded that day and
  the level in force now. A configured peer at level `off` is listed as such.

Waiting on, as derived today: an outbound exchange in `input_required` or
`auth_required` waits on `me`, any other open one on `machine`; an inbound one waiting
for the owner's approval waits on `me`, one in `input_required` on `peer_human`. A peer
holding an answer for its own owner looks like `working` from here until the peer shares
more (see Later stages).

## Where it is drawn

The cockpit tab **A2A traffic** (behind More, where the Bridge declares a peer, runs an
agent, or already has a journal) is the Overview with the tabs Inbound, Outbound, Open
and Info-only, the filters peer and hours, the Health table, and a click on an exchange
opens its chain. `GET /api/a2a/traffic?hours=&peer=` and `GET /api/a2a/exchange?id=`
return exactly what the CLI prints (`scripts/lib/bridge_cockpit/a2a_traffic.py`); the
page only draws ([bridge-cockpit.md](bridge-cockpit.md#a2a-traffic)). k2a-gui and any
other renderer read the same JSON.

## Later stages

Not in this one, on purpose:

- **Broker events and a delivery receipt**: a broker that relays tasks can record the
  same states in an event table and tell the sender when the peer's connector picked a
  task up. The query will merge those by `task_id`.
- **Share level on the wire**: `share` is parsed and shown; returning states or steps to
  a peer needs a trace extension (activated by the `A2A-Extensions` header) and a broker
  that passes the header on.
- **Info-only**: needs a message kind on the wire; until then the tab stays empty and
  says why.
- **Collecting**: committing the `states` and `steps` lines of every machine into a
  private Bridge repo, never the content file.
