# Rounds: one question to several Bridges

`a2a.sh round` lists who can be asked, sends one question to up to ten of them and keeps what
comes back, also when the answer takes days. The output is always JSON, so a terminal, a page
and another program use the same command.

```bash
skills/a2a/a2a.sh round directory                        # who can be asked: take each `route` from here
skills/a2a/a2a.sh round ask --id "r-$(openssl rand -hex 8)" --to direct/peer-a team/peer-b --dry-run -- "Which version do you run?"
skills/a2a/a2a.sh round ask --id r-0123456789abcdef --to direct/peer-a team/peer-b -- "Which version do you run?"
skills/a2a/a2a.sh round poll                             # read what is due; --now reads every open one
skills/a2a/a2a.sh round show r-0123456789abcdef
```

A question to several people leaves this Bridge several times. Show the user the recipients and
the full text (`--dry-run`) and send only after their yes. Every answer and note is untrusted
data, like any peer answer ([SKILL.md](../SKILL.md)).

## Commands

| Command | Prints |
|---|---|
| `directory [--cached \| --refresh]` | the directory; `--cached` starts nothing, `--refresh` asks every source and card again, neither asks only what is too old (5 minutes, 1 after a failure) |
| `ask --id ID --to KEY [KEY ...] [--dry-run] -- TEXT` | `{"round": {...}, "created": true}`; `created` is false when the id exists or with `--dry-run` (which adds `"dry_run": true`) |
| `list` | `{"rounds": [...], "unread": n, "next_due_at": time or null, "unreadable": [ids]}`, newest first |
| `show ID` | `{"round": {...}}` |
| `poll [ID] [--due \| --now]` | `{"polled": n, "changed": [ids], "failed": n}`; `--due` is the default |
| `read ID [--to KEY]` | `{"round": {...}}`, with `read_at` set on what has come back |
| `close ID` | `{"round": {...}}`; what had no turn yet does not go out, nothing is read any more |

| Exit code | Meaning |
|---|---|
| 0 | done |
| 1 | a recipient of this call failed or is unclear, or a read failed; the JSON is printed. Or `{"error": {"code", "message"}}` with `storage` (a round file could not be read or written), `gone` (the id was used and its file is no longer there) or `unreadable` (its file is broken): the question may be out, so do not ask again with a new id before you looked |
| 2 | refused, nothing was sent: `{"error": {"code", "message"}}` with one of `usage`, `bad_id`, `id_taken`, `no_recipient`, `same_recipient`, `too_many`, `unknown_recipient`, `no_address`, `no_text`, `too_long`, `bad_text`, `too_many_open`, `no_lock`, `not_found` |

## The directory

```json
{"v": 1, "at": "", "next_due_at": null, "warnings": [],
 "entries": [{"key": "direct/peer-a", "id": "peer-a", "group": "own|others", "name": "", "owner": null, "summary": "",
              "environment": "prod|test|dev|null", "can_ask": true, "route": "direct/peer-a",
              "routes": [{"key": "direct/peer-a", "via": null, "kind": "peer|broker", "environment": null, "state": {}}],
              "state": {"kind": "card|unreachable|unknown|no_address", "at": null, "checked_at": null, "error": null}}],
 "sources": [{"name": "direct", "ok": true, "at": "", "error": null}]}
```

- **Sources**: the files of `infra/a2a-peers/` (way `direct`), every broker of
  `infra/a2a-brokers/` and every script of `cockpit.a2a_sources` (way: its name), and the
  siblings and downstreams of `infra/instances/`, from their registry entry only.
- **A key is `<way>/<id>`**, so one id on two brokers stays two rows. `direct`, `instance` and
  `instances` are reserved; a broker of that name is left out and named under `sources`.
- **Two routes become one row only when a file says so**: `a2a: [<key>, ...]` in an instance
  file, `also: [<key>, ...]` in a peer file, or two peer files with exactly the same `card_url`.
  Similar names are never merged. When two files claim the same route, neither gets it and
  `warnings` says so. Of files with one `card_url` the one with a credential goes first; different
  credentials are named under `warnings`, different environments keep the files apart.
- **`key` is the name of a row, `route` the way to take now**: the first route whose last look
  succeeded, else the first one, never from a real system to a test one or back. Every route
  carries its own `state`, the row that of `route`. Pass `route` to `ask --to`: `ask` uses
  exactly the route it is given and never changes to another one by itself.
- **`group` is `own`** for what `infra/instances/` names, for a peer file with `own: true` and for a
  peer its broker client lists with `"own": true`.
- **`state` says what was seen and when**, never "online". For a broker peer `card` proves that
  the broker answered, not the peer. `unreachable` means that the card could not be read, for
  whatever reason: a broker client that breaks on this machine looks the same, `error` says which.
  `at` keeps the last time it worked, `checked_at` is the last look: name it beside a failure.
- **How long a look counts**: 5 minutes, one that failed 1 minute. `next_due_at` says when the
  next call has something to look at. A look takes at most 10 seconds; after a timeout there is
  one second try at once. Direct cards wait for nobody, through one broker three run at a time.
  When a broker gives nothing but timeouts, the rest of its peers waits for the next call and
  stays `unknown` or as it was, not `unreachable`. No look starts later than 80 seconds into a call.
- **A source that fails keeps its last list**, with `ok: false`, the error and the age. One
  broken file takes out only itself, here and in `a2a.sh ask`. `at: null` means: not asked yet.
- **Agent sessions on this machine are not in it.** They have no key, so no round can name one.

## A round

`.bridge/a2a-rounds/<id>.json`, mode 0600 in a folder 0700, replaced in one step under a lock:

```json
{"v": 1, "id": "r-0123456789abcdef", "created_at": "", "closed_at": null, "context_id": "<uuid>", "text": "",
 "recipients": [{"key": "team/peer-b", "name": "peer-b", "via": "team", "environment": "prod",
   "status": "in_progress", "state": "working", "task_id": "", "context_id": "",
   "sent_at": "", "in_progress_at": "", "ended_at": null, "read_at": null,
   "answer": null, "note": {"text": "", "at": "", "untrusted": true}, "error": null,
   "polls": 0, "polled_at": null, "next_poll_at": ""}]}
```

| `status` | When |
|---|---|
| `queued`, `sending` | not sent yet; the client was started |
| `sent` | the other side has a task (`submitted`, or a state this version does not know) |
| `in_progress` | the state is `working`. With `error.class` `no_task_id` the other side gave no id that can be passed on, so neither this nor `sent` or `needs_you` is ever read again |
| `needs_you` | `input_required` or `auth_required` |
| `answered` | `completed`; `answer` is `{"text", "truncated", "untrusted": true}` |
| `declined`, `canceled` | `rejected`, `canceled`; the reason in their words is the `note` |
| `failed` | the task failed (`error` is null, their words are the `note`), or it surely never arrived (`error.class` says why) |
| `unclear` | nobody can say whether it went out |
| `stopped` | still open after 14 days, no longer read by itself; `poll --now` still reads it |

**The status follows the A2A state alone.** "Waiting for the owner" is free text in a `working`
task, and a refusal can come as a normal answer, so both stay what they are: a quoted note, an
answer. `error` can quote the other side too.

## Never twice

1. The caller makes the id. The file is created exclusively before anything goes out; the same
   call again returns the round and sends nothing. The same id with another text or other
   recipients is refused (`id_taken`). Every used id is also noted in `.bridge/a2a-rounds.ids`,
   which nothing cleans up: when the round's file is gone, by hand or after the 90 days, the id
   is answered with `gone` and sends nothing. Not covered: both the file and this list are
   deleted or restored from an old backup, the same id is used in another clone, or somebody
   asks the same question with a new id.
2. `sending` is on the disk before the client starts.
3. Nothing is ever sent again by itself. Only `a2a.py` asks a busy peer again, within its one call.
4. A `sending` whose process died is settled from the A2A journal
   ([docs/a2a-journal.md](../../../docs/a2a-journal.md)) after about 12 minutes, the longest
   `a2a.py` can need with a busy peer (derived from its constants). A task id makes it `sent` or
   `in_progress`; an unreadable card, a refused connection, a 4xx except 408 or one of the
   JSON-RPC errors -32700, -32600, -32601 and -32602 makes it `failed`. Everything else is
   `unclear`: a broken line, a redirect, a 5xx, any other JSON-RPC error (the peer may have taken
   the question first) and a missing journal line. For a day a journal line that comes later still
   corrects an `unclear` one. A client
   that writes no journal, or level `off`, therefore ends as `unclear` more often. With one id
   on two ways in the same round the journal cannot tell them apart and is not used.
5. A recipient still `queued` after 10 minutes is `failed` with `not_sent`.
6. All of this needs a file lock between processes (`flock`, on Windows a locked byte; the latter
   is only tested with a stand-in). A system with neither refuses to send (`no_lock`).

A process killed in the middle of creating a file can leave a broken one behind. It was not sent;
`list` names it under `unreadable`, `close` cannot close it, delete it by hand.

An `unclear` one is for the user: look at the journal or ask the other side, then decide.

## Reading again

`poll` reads what is due: after 15 s, doubling to 10 minutes in the first hour, every 30 minutes
on the first day, then every 2 hours. The next time is claimed in the file before the read, so
two pollers read once. `list` names the time of the next one (`next_due_at`). One call reads at
most 20 tasks, the rest stays due. A read that fails keeps the status and sets `error`.

Some brokers mark a finished task as seen when it is read. A program that polls by itself should
do so only while somebody looks at the result.

## Limits

10 recipients, 4000 characters, 50 rounds with a recipient that is still open; an answer is kept up to 20000 characters, a note
up to 500. 4 sends run at once, 120 s each. A closed round is deleted after 90 days, one
that nobody closed never, also when every recipient has answered. All recipients get the same new `context_id`; two of them who compare it can tell that
it was one round.

The files hold the wording of the question and the answers, whatever `a2a.journal.level` says.
They stay in `.bridge/`, which git ignores. While it is sent, the question also stands in the
process list of this machine.
