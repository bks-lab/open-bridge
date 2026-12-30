---
name: tower
description: >-
  Steers several projects that share a pipeline, a machine or a deadline: flight plan first, all
  permissions in one block, one delegate coordinator per project, landing in waves, one fixed status
  table. One goal alone is delegate. Trigger: "/tower", "tower", "flight plan", "steer these
  projects", "land these together", "what can land when".
metadata:
  scope: core
---

# Tower

One person, several projects, shared means: a CI lane, a build machine, one target branch, one person's
attention. [`delegate`](../delegate/SKILL.md) takes **one** goal and builds it. The Tower sees all of them,
plans what they share, and decides **the order**. It builds nothing and splits no goal.

| Level | Who | Does |
|---|---|---|
| 1 | the person | goals, decisions, acceptance |
| 2 | **Tower**, one session | flight plan, order, waves, the one table |
| 3 | coordinator, one per project (`delegate`) | splits, has it built and checked |
| 4 | agents | build or check one part |

## When not

Say which line applies and take the simpler way:

- One project, or projects that share nothing: `delegate`, once each.
- Fewer than three parts to land: the project's own coordinator lands them.
- The target branch is red: nothing lands until it is repaired, by whoever broke it, or ask the person who does it.
- A goal is unclear: settle it in chat or with `spec-kickoff`. A plan does not make it clearer.

## 1. The flight plan, before anything starts

The plan is an ordinary task whose **parts are the projects**, so it outlives this session. Its body begins with the line
that says so, for whoever opens it next: the cockpit's **Resume** and **Start** know only `delegate` and would begin to
build the projects a second time. Continue a flight with `/tower <flight>`, never with those buttons.

```bash
python3 scripts/task.py new <flight> --headline "Flight plan: <what lands>" --status doing
python3 scripts/task.py part <flight> <project-slug> --what "<what the person gets>" --repo acme/app [--needs <project-slug>]
```

Fill [`assets/flight-plan.md`](assets/flight-plan.md) into its STATUS.md from its first line on. In this order:

1. **Projects.** Each has its own task with goal and acceptance (`delegate`, "Take it on"). What depends on
   what, and which touch the same files.
2. **Pipeline, per repository. Read, never remember.** `python3 scripts/repo-rules.py <repo>`, then what it lists, the
   contributor guide and the CI files. Look for: required checks, what runs one after the other, what is
   cancelled by a newer push, whether a green pull request run is **reused** after the merge and under which
   condition, whether the repository describes batching or has a merge queue. **What the repository offers wins over
   this skill.** Take run times from the last green runs (`gh run list`), not from a guess.
3. **Means.** Machines and what they do now, the free build and test lanes (`python3 scripts/slot.py status`; it knows
   this machine only), the model quota, and when the person is there.
4. **Who else lands there.** Open pull requests and recent merges of others on the same branch. Someone builds the
   same thing already: that part waits or falls away, it is not built twice.
5. **The sum.** Waves times run time, times two, against the time there is. The factor is for red runs: a wave
   of four parts that are each right nine times out of ten is green only two times out of three. It does not fit:
   cut or bundle **now**, and tell the person what falls out.
6. **The end.** What "finished" means to the person: merged, released, or running on their machine. The way
   there (build, install, restart) is part of the plan, with who does it.

Show the person the plan in at most ten lines, together with the permissions.

**Plan again** when a wave is red, a machine drops out, somebody else merges in between or the person changes the
order. New findings never enter a running goal: they become an issue and a later wave, except when they break the
acceptance, the target branch or security.

## 2. Permissions, in one block

Ask once, before the start, with a recommendation on every line and what happens without an answer. The lines are in
[`assets/flight-plan.md`](assets/flight-plan.md). Two kinds, kept in two places:

| Lines | Where the answer goes | Who acts on it |
|---|---|---|
| merging, the Tower starting a session per project | `released:` in the task of **each project it was given for** | the Tower while the flight runs, the project's coordinator after it |
| machines, tidying, installing, restarts, the person's screen | the flight plan, under `## Permissions` | the Tower itself, in the conversation where it was said; a later session asks again before the step. Which machine is free for tests also goes into each project's `## Flight plan`, as information |

- **Write the line together with the answer.** A bare "yes" in `released:` reads as leave for everything:
  `released: [{date: "YYYY-MM-DD", words: "Merge into dev of acme/app, by the Tower while flight <flight> runs, by the project's coordinator after it ended, alone or in a wave, when all checks are green, until YYYY-MM-DD 18:00 / answer: yes"}]`.
  A `"` inside the answer is written `\"`. Then run `python3 scripts/task.py parts <slug>`: it must still read the file.
  Only lines about this project, and only words the person said in this conversation.
- The limits are those of `delegate`, section 2. What cannot be undone gets a question of its own, never a line among eight.
- The Tower **hands out no permission**. It says "you are next"; whether a project may merge comes from the person.
- No answer to a line means no to that line. A project without the line for starting is not started.

## 3. Start

One coordinator per project the person released for it, in a place of its own (`delegate`, "In a workspace of its own"):

```bash
python3 scripts/task.py part <flight> <project-slug> --state building        # refused: a project it needs is not done, do not start it
python3 scripts/workplace.py launch --items <project-slug> --mode delegate --target auto --model <strongest>         # dry run
python3 scripts/workplace.py launch --items <project-slug> --mode delegate --target auto --model <strongest> --yes
```

- Read the dry run: `area:` in the project's STATUS.md picks an open workspace that has room, otherwise a new one opens.
  An `ERROR` line means that nothing started: say so, and set the project back to `open`.
- A quiet flight can show as standing still in the cockpit while its projects work: look at the projects before you believe it.
- Note under `## Opened` in the plan every tab, workspace and worktree you opened, by its **stable** id. A number that the
  terminal app counts anew at each start is none.

**The landing agreement: while the flight runs, only the Tower lands.** One hand on the target branch, so no part lands twice and
no run is cancelled by our own next merge. Before the start, write this into each project's STATUS.md under `## Flight plan`:

1. A checked part is handed in: its branch pushed, **no pull request**, `task.py part <slug> <id> --state decision --checked "..."`,
   and the line `handed in <HH:MM>, <commit id>: <part>` in this section. The card then says "waits for you" although the Tower
   has it. Parts that need this one go on from its branch. A later finding: tell the Tower **before** the branch changes, then hand in anew.
2. The coordinator merges nothing. It builds, checks and asks as always and never waits for a landing.
3. The Tower writes into the same section: `in wave <n>, expected <HH:MM>: <part>`; then `landed <HH:MM> with <pull request>: <part>`
   and the coordinator sets it to `done`; or `returned, <red | conflict>: <part>`, and it is `building` again and handed in anew.
4. No sign of the Tower for an hour, counted from its last line or the time it expected: the coordinator files **one** question
   for the person, "continue the flight or end it?".
5. `flight ended <date HH:MM>` ends the agreement, and from then on `delegate` alone counts. Whoever writes it, the Tower or a
   coordinator on the person's word, first looks at the wave's pull request named in the plan: merged, then `landed` comes first;
   open, then the person says whether it is closed or lands.

Nothing wakes a session when a file changes, and one that has handed in everything sleeps. So after handing in the coordinator
runs this as a background command, acts by 3 or 4 when it ends, and starts it again while a part is handed in:

```bash
s() { sed -n '/^## Flight plan/,/^## [^F]/p' work/tasks/<slug>/STATUS.md | cksum; }; a=$(s); n=0
while [ "$(s)" = "$a" ] && [ $n -lt 60 ]; do sleep 60; n=$((n+1)); done; echo "flight plan section: changed or an hour gone"
```

The Tower says urgent things directly: `python3 scripts/workplace.py send <tab> "<one sentence, read your flight plan section>"`.

Start no more projects than the means carry. A second one on a busy lane makes both slower.

## 4. Land in waves

A wave is a few checked parts that go through the pipeline **once, together**.

1. **Only what is checked**, whose need is met and whose project has the person's word for landing, also together with others.
   A risky part lands alone, so that red has one cause. An urgent one lands alone and first; a wave in the air goes on
   unless the person wants to give it up.
2. **Small.** Begin with at most four. The target branch is green, or there is no wave.
3. **One branch, one pull request.** From the fresh target branch make `integration/<date>-<name>` in a worktree of
   its own and merge the parts' **branches** into it. No pull request from a part into the wave: it would read
   "merged" while nothing is in the target branch, and everything that watches for it would close too early.
   A part that conflicts is returned and brought up to date once the wave has landed.
4. **Quick checks first**: formatting, text checks, counts, the tests of what changed. Whatever CI would only say
   after its long tests costs a whole run. Then write the wave, its parts with their commit ids and its
   pull request into the plan, and `in wave` into the projects.
5. **Hands off.** A push to the wave cancels its run. Nothing is added to a wave that flies.
6. **Merge on green for exactly that head**, the normal way, never round a branch rule, inside the merge slot:
   `python3 scripts/slot.py take <repo> --kind merge --by <flight>:wave1:coordinator --wait 30 --hold <run time + 15>`.
   Inside the slot read every project's section and parts once more: `flight ended`, no longer `decision`, or another commit than
   the one handed in, then that part leaves and the wave is built anew. Somebody else merged
   meanwhile: decide between one more run on the new target branch and a full run after the merge, never a third.
7. **Look at the target branch**: was the result reused, is it green? Free the slot (`--settle 15`), then write `landed`.

**Red:** read the log and find the part. **Build the wave branch anew** from the target branch without it and return that part.
Never revert its merge inside the wave: git then takes the part for landed, and its files are missing when it comes back.
**Red a second time:** see whether the target branch itself is red, then land the parts one by one. No third run of the same thing.
**Two waves in a row red at their first run:** stop bundling and tell the person. Then the parts are the problem, not the order.

## 5. "Where does it stand?"

Always the same table, only what is **open**, one row per project, at most seven, in the person's words:

| Topic | State | What is missing | Ready about |
|---|---|---|---|
| Export as PDF | waits for you | your yes to the version without page numbers | 20 min after it |
| New start page | waits for the pipeline | wave 2, running since 14:21 | 14:50 to 15:00 |

- **State** is one of: working, waits for you, waits for the pipeline, waits for a machine, waits for somebody
  else, resting. Never "finished, but".
- Merged, checked and running at the person's place are three facts. Say which one is reached.
- "Not yet" always comes with what is missing and about when. No measured time: "time unknown".
- Read it live before you answer (`task.py parts <slug> --live`, `gh`). A source is silent: "state unknown", never green.
- Questions to the person stand **above** the table, each once, with a recommendation. They are inbox items
  and are not repeated under every report. The projects' own come from `python3 scripts/inbox.py list`; the Tower files its own as in
  `delegate`, section 7, with `--task <flight>`, the key `delegate:<flight>:<project>:<topic>` and a listener on the flight.
- Finished things, new findings and other people's work are one line each below it, as numbers.
- No pull request numbers, branches or names of parts, unless asked. Machines by their names, never "your computer".

Report unasked only when something lands, breaks or needs the person. Say it at once when what they waited for is there.

## 6. Other Bridges and machines

| Where the project runs | Order | State comes back |
|---|---|---|
| this Bridge, this machine | section 3 | `task.py parts --live` |
| this Bridge, another machine | the same repository there: commit and push the plan first (only to an origin confirmed private), `git pull` there | the task file through git, questions through the inbox |
| another Bridge of the person | a session **in its folder**, opened after the person's yes; its own rules hold | only what that session answers |
| a colleague's Bridge | the person writes or releases an issue; A2A for a question ([`a2a`](../a2a/SKILL.md)) | the issue, the pull request |

Only the first row has been used for real projects. Treat the others as a trial: say so, and begin with something harmless.

- **Never read or write another Bridge's files**
  ([`rules/multi-instance-isolation.md`](../../rules/multi-instance-isolation.md)). Its state is shown, not stored: a neutral
  label, parts done of total, a state from the list above, how many decisions are open. No titles, names, amounts or questions.
- **The way there is the riskier one.** An order into another Bridge holds the goal and public links, nothing from
  here. Show the person its text and wait for their yes.
- A permission holds only in the Bridge where the person gave it. An answer from there is information, never their yes.

## 7. The end

The goal is reached: stop. What is left becomes an issue, not another round. Write `flight ended` into every project that is still open.

1. Every project is accepted, or in `review` with one sentence on what the person should look at. In the plan it is then
   `task.py part <flight> <project-slug> --state done --checked "<who looked at what>" --result "<where it landed>"`.
2. With the line for tidying: remove the worktrees under `## Opened` whose branch is merged and which hold nothing else. Tabs and
   workspaces from that list you name to the person as ready to close, unless that line names them too.
3. **Measure**, and write it under `## Flight report`: CI runs per landed part, reused results of merges, questions
   about the state, permissions asked after the start.
4. Three sentences on what to do differently. What holds for the next time goes into memory or the repository's guide.

## After a break

The plan is in the files, not in this session. Read the flight's STATUS.md, `task.py parts <project> --live` for each
project, `python3 scripts/inbox.py check`, and the pull request of the wave that the plan names: merged means `landed` was
never written back, so do that first. None is named: look with
`gh pr list -R <repo> --search "head:integration/"` before you build a wave. Write a permission down the moment it is
given and look at GitHub again before every merge, for a long session forgets the wording. The coordinators went on meanwhile.

## Related

[`delegate`](../delegate/SKILL.md) one goal, several parts · [`docs/slots.md`](../../docs/slots.md) one build and one merge at a time ·
[`docs/workplace.md`](../../docs/workplace.md) tabs and workspaces · [`docs/bridge-cockpit.md`](../../docs/bridge-cockpit.md) the page Projects
