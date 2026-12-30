# The flight plan

Copy the first block into the flight's STATUS.md, the second goes to the person. Delete what does not apply.
Every number has a source or is marked as an estimate.

```markdown
## Flight plan

As of <YYYY-MM-DD HH:MM>. Finished means: <merged | released | running on which machine>. By: <time, or none>.

| Repository | Target branch | Required checks | One full run | Reused after a merge when | Who else lands there |
|---|---|---|---|---|---|
| acme/app | dev, green since 14:02 | tests, lint | 27 min (last 5 green runs) | the run was green and dev did not move | two others, about four a day |

| Machine | Used for | Now |
|---|---|---|
| build-mac | tests | free |

| Wave | Parts (project: branch) | Flies about | State |
|---|---|---|---|
| 1 | export: feat/export, search: fix/search | 14:30 | planned |
| alone | signin: feat/passkey (risky) | after 1 | planned |

Sum: 2 landings x 27 min x 2 = 108 min, there are 180 min.
Falls out if it gets tight: <what>.

## Opened

- workspace <stable id> for <project>, worktree <path>

## Flight report

| Measure | Value |
|---|---|
| CI runs per landed part | |
| merges whose result was reused | |
| questions about the state | |
| permissions asked after the start | |
```

## The permissions, in one message

```text
Permissions for <projects>, until <date and time>. Yes, no or your own words per line:

1. Merge into <branch> of <repository> when <all checks are green on that head>. Recommended: yes
2. Use <machine> for tests when it is free, CI goes first. Recommended: yes
3. Checks: small = tests, normal = one checker, risky = two. Recommended: yes
4. Remove what we opened ourselves once it is merged and empty. Recommended: yes
5. After the last merge build it and install it on <machine>, restart only after a word from you. Recommended: yes
6. Use your screen for a test between <from> and <to>. Without a window: no screen test.
7. Start a coordinator again when its session ended. Recommended: yes

Without an answer: everything is built and checked, nothing is merged or installed.
We still ask you about: a change of the goal, somebody else's work, losing data, anything outside.
```
