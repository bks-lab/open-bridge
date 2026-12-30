# The flight plan

Copy the first block into the flight's STATUS.md, the second goes to the person. Delete what does not apply.
Every number has a source or is marked as an estimate.

```markdown
> Run by the skill `tower`. The parts of this task are projects with coordinators of their own: do not split, hand out
> or build them. Read `skills/tower/SKILL.md` first.

## Flight plan

As of <YYYY-MM-DD HH:MM>. Finished means: <sent | signed | decided | merged | running on which machine>. By: <time, or none>.

| Shared gate | Passes one thing in | Who else uses it | Source |
|---|---|---|---|
| the lawyer's review | 2 days, up to five contracts at once | sales | her mail of 12 January |

Only for code:

| Repository | Target branch | Required checks | One full run | Reused after a merge when | Who else lands there |
|---|---|---|---|---|---|
| acme/app | dev, green since 14:02 | tests, lint | 27 min (last 5 green runs) | the run was green and dev did not move | two others, about four a day |

| Machine | Used for | Now |
|---|---|---|
| build-mac | tests | free |

| Wave | Parts (project: branch) | Flies about | Pull request | State |
|---|---|---|---|---|
| 1 | export: feat/export, search: fix/search | 14:30 | | planned |
| alone | signin: feat/passkey (risky) | after 1 | | planned |

Sum: 2 landings x 27 min x 2 for things that come back = 108 min, there are 180 min.
Falls out if it gets tight: <what>.

## Permissions

- <date>: "<the line as asked>" / answer: "<their words>" (only the lines the Tower acts on itself)

## Opened

- workspace <stable id> for <project>, worktree <path>

## Flight report

| Measure | Value |
|---|---|
| passes through the gate per thing landed (code: CI runs per part) | |
| questions about the state | |
| permissions asked after the start | |
```

## The permissions, in one message

Only the lines this flight needs, others in the same form: "Ask the three venues for a price in your name, text below" or
"Spend up to 200 euros on the room" is a line too. Lines 2, 4 and 6 are only for code. Sending stays the person's click unless their rules say otherwise.

```text
Permissions for <projects>, until <date and time>. Yes, no or your own words per line:

1. The Tower starts one session for each of: <projects>. Recommended: yes
2. Merge into <branch> of <repository>, by the Tower while this flight runs, by the project's coordinator after it ended, alone or together with other parts in one pull request, when all checks are
   green on that head. Recommended: yes
3. Start a coordinator again when its session ended. Recommended: yes
4. Use <machine> for tests when it is free, CI goes first. Recommended: yes
5. Remove what we opened ourselves (worktrees, tabs, workspaces) once it is merged and empty. Recommended: yes
6. After the last merge build it and install it on <machine>, restart only after a word from you. Recommended: yes
7. Use your screen for a test between <from> and <to>. Without a window: no screen test.

A line without an answer counts as no. Without line 1 nothing starts.
We still ask you about: a change of the goal, somebody else's work, losing data, anything outside.
```
