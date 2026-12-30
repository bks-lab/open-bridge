---
summary: "Slots: one build slot and one merge order per repository (or per named machine), shared by every agent session on a machine across all projects and Bridges. Every wait has an upper limit, and a dead or forgotten holder never blocks alone."
type: guide
last_updated: 2026-12-30
related:
  - ../scripts/slot.py
  - ../scripts/tests/test_slot.py
  - workplace.md
---

# Slots

Several agent sessions on one machine often work on the same repository at the
same time. Without an agreement between them three things go wrong:

- they all build at once, the load climbs far past the number of cores, and
  every build gets many times slower;
- one waits without limit for a test run another session left open;
- they merge into one branch in quick succession, and each merge cancels the CI
  run of the one before, so no merge is ever checked.

A **slot** is that agreement. There is one `build` slot and one `merge` slot per
key, and one holder per slot. The key is a repository (`owner/repo`) or a
machine (`machine:<name>`, for a build machine that also runs CI). The state is
machine-wide, outside every repository and every Bridge, so sessions from any
project see the same slots.

## Commands

```bash
python3 scripts/slot.py take <key> --kind build|merge --by <who> [--wait <minutes>] [--pid <pid>] [--hold <minutes>]
python3 scripts/slot.py free <key> --kind build|merge --by <who> [--settle <minutes>]
python3 scripts/slot.py status [<key>] [--json]
```

| Exit | Meaning |
|---|---|
| 0 | granted, or freed |
| 3 | not granted within `--wait` (default 0: answer at once) |
| 2 | wrong usage |
| 1 | anything else, also `free` of a slot somebody else holds |

A typical build:

```bash
python3 scripts/slot.py take example-org/widget --kind build --by session-7 --wait 20   # exit 3: report the line, do not build
make test
python3 scripts/slot.py free example-org/widget --kind build --by session-7
```

A typical merge, with a pause so the target branch's CI gets a full run:

```bash
python3 scripts/slot.py take example-org/widget --kind merge --by session-7 --wait 30
gh pr merge 42 --squash
python3 scripts/slot.py free example-org/widget --kind merge --by session-7 --settle 15
```

## The rules

**One holder, first come first served.** A caller that waits stands in the line
while it waits, and `status` shows it there. It leaves the line when it is
granted, when `--wait` runs out, or when it ends (killed, interrupted). A caller
without `--wait` never enters the line and never jumps it: a free slot with
somebody waiting goes to the first in line.

**Every wait ends.** When `--wait` runs out the answer is exit 3 and one line on
stdout naming who holds the slot, since when, and the caller's own place in the
line, for example:

```
slot: example-org/widget (build) not granted within 5 min: held by session-3 (pid 4242) since 2026-12-30T10:02:11+01:00 (12 min); you are place 2 in line
```

**Nobody blocks alone.** The next caller passes over a holder

- whose process is gone: `--pid`, by default the parent of the call past any shell
  (`sh`, `bash`, `zsh` and the like), which is the agent behind the shell. An agent's
  shell tool usually starts one shell per call, and that shell ends with the call;
  the agent lives on. So a session that ends frees its slot, and one that is still
  working keeps it; or
- who holds longer than the maximum: build 60 minutes, merge 30, `--hold` per take.

Passing over prints one line on stderr (`slot: passed over session-3 on ...: pid
4242 is gone`). Nobody has to free a slot by hand. A waiter whose own process is
gone drops out of the line the same way.

**Settle.** `free --settle <minutes>` keeps the slot closed for that long after a
merge. The next caller waits (or gets exit 3 with "settling until ..."), so each
merge gets a complete CI run on the target branch before the next lands. Only the holder who frees may set a settle pause; `free --settle` by anybody
else is exit 1 and changes nothing.

**No option switches a limit off.** `--hold` and `--wait` are at most 240 minutes,
`--settle` at most 120, `--pid` between 1 and 4194304. A value above that, or
`inf`, `nan`, or a negative one, is exit 2. A holder whose pid cannot be checked
is passed over. A live holder whose `since` lies in the future (the clock went
back) is never passed over for it: its start is set to now, so the maximum hold
still bounds it, and there are never two holders. A state file of the wrong shape
costs one line on stderr and its bad entries, never a crash. A file whose name
spells the key another way (`build.Example-Org%2FWidget.json`) is shown and taken
under its canonical key and merged into the canonical file.

**A stopped waiter blocks nobody.** Each waiter stores its own deadline
(`until`) in its entry and leaves the line once it has passed, whatever its pid
says; a caller checks its own deadline before it may be granted, so it is never
granted past its `--wait`. A free slot goes to the first waiter seen within the
last 30 seconds (or 10 polls, whichever is longer). A waiter not seen for that
long (stopped with Ctrl-Z, hung) is skipped for this grant and keeps its place if
it comes back before its `until`. So nobody holds a free slot back longer than
30 seconds.

**Keys** are casefolded and lose a trailing `.git`, since repository names on
GitHub ignore case: `Example-Org/Widget.git` and `example-org/widget` are one
slot on every file system. `status --json` shows the casefolded key.

## Status

`status` prints one readable line per slot that is held, has a line, or is
settling; `status <key>` only that key. `status --json` prints:

```json
{"slots": [{"key": "example-org/widget", "kind": "build",
            "holder": {"by": "session-3", "pid": 4242, "since": "2026-12-30T10:02:11+01:00"},
            "waiting": [{"by": "session-7", "since": "2026-12-30T10:10:40+01:00"}],
            "settle_until": null}]}
```

A reader that only looks (the cockpit, `task.py parts`) calls `read_slots()` in
`scripts/slot.py`: the same list, the same rules applied to a copy, no lock and
no write; a file it cannot read is no slot.

`holder` and `settle_until` are `null` when there is none. Times are ISO 8601
with the local offset. `status` applies the rules too, so a dead holder is passed
over when somebody looks.

## Where the state lives

One JSON file per slot in `$BRIDGE_SLOTS_DIR` when it is set (tests use it),
else `$XDG_STATE_HOME/open-bridge/slots/`, else `~/.local/state/open-bridge/slots/`.
Each change happens under an exclusive lock on the slot's `.lock` file and is
written atomically. A slot with no holder, nobody waiting and no settle has no
file. `BRIDGE_SLOTS_POLL` sets the seconds between two looks of a waiting caller
(default 1).

Standard library only, macOS and Linux. On Windows the lock uses `msvcrt`, and
whether a process is alive is not asked (the only way to ask there can end the
process), so a holder is passed over only once it holds past the maximum.
