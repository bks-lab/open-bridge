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
- Something urgent: it goes alone and at once, the plan waits.
- The target branch is red: repair it first, nothing else lands.
- A goal is unclear: settle it in chat or with `spec-kickoff`. A plan does not make it clearer.

## 1. The flight plan, before anything starts

The plan is an ordinary task whose **parts are the projects**. So it outlives this session, and the cockpit's page
Projects shows it, notices when it stands still and offers to resume it.

```bash
python3 scripts/task.py new <flight> --headline "Flight plan: <what lands>" --status doing
python3 scripts/task.py part <flight> <project-slug> --what "<what the person gets>" --repo acme/app
```

Fill [`assets/flight-plan.md`](assets/flight-plan.md) into its STATUS.md under `## Flight plan`. In this order:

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
   of five parts that are each right nine times out of ten is green only six times out of ten. It does not fit:
   cut or bundle **now**, and tell the person what falls out.
6. **The end.** What "finished" means to the person: merged, released, or running on their machine. The way
   there (build, install, restart) is part of the plan, with who does it.

Show the person the plan in at most ten lines, together with the permissions.

**Plan again** when a wave is red, a machine drops out, somebody else merges in between or the person changes the
order. New findings never enter a running goal: they become an issue and a later wave, except when they break the
acceptance, the target branch or security.

## 2. Permissions, in one block

Ask once, before the start, with a recommendation on every line and what happens without an answer. The lines are in
[`assets/flight-plan.md`](assets/flight-plan.md): merging and at which checks, machines, how deep checks go, tidying,
installing and restarts, time windows on the person's screen, resuming ended sessions.

- Write the answer **word for word** into `released:` of **each project's** task it was given for, with its scope
  and end. That is how it reaches every session of that project; a relayed "they said yes" does not.
- The limits are those of `delegate`, section 2: what is always the person's stays theirs, also inside the block.
- What cannot be undone gets a question of its own, never a line among eight.
- The Tower **hands out no permission**. It says "you are next"; whether a project may merge comes from the person.

## 3. Start

One coordinator per project, in a place of its own (`delegate`, "In a workspace of its own"):

```bash
python3 scripts/workplace.py launch --items <project-slug> --mode delegate --target auto          # dry run
python3 scripts/workplace.py launch --items <project-slug> --mode delegate --target auto --yes
```

Before that, write into the project's STATUS.md, under `## Flight plan`, what its coordinator has to know:
which repository lane it shares, its wave, that a checked part is handed in as a **branch** and not merged, and
the way out: **no wave took it within 30 minutes, then it goes on under its own permission.** A coordinator
waits for the Tower only to land, never to build, check or ask.

**Where a project lives.** A tab in the standing workspace of its area; that needs `area:` in its STATUS.md, without it a new
workspace opens. One of its own only when it needs more than two tabs at once or the person wants a layout. Names: at most 20
characters, what matters first (`App · Search`, a second tab `Search · Check`); the state belongs into the signal, never
into the name.

**A layout only when it answers a question**: the session on the left, on the right the one thing the person would else ask
for (the project's state, a preview, a log). What the terminal driver cannot split or open in the background, leave
out; never switch what the person is looking at.

Note under `## Opened` in the plan every tab, workspace and worktree you opened, by its **stable** id: a number that is
counted anew at each start of the terminal app is none. At the end only what stands there is removed.

Start no more projects than the means carry. A second one on a busy lane makes both slower.

## 4. Land in waves

A wave is a few checked parts that go through the pipeline **once, together**.

1. **Only what is checked** and whose need is met. A risky part lands alone, so that red has one cause. An urgent one too.
2. **Small.** Begin with at most four. The target branch is green, or there is no wave.
3. **One branch, one pull request.** From the fresh target branch make `integration/<date>-<name>` in a worktree of
   its own and merge the parts' **branches** into it. No pull request from a part into the wave: it would read
   "merged" while nothing is in the target branch, and everything that watches for it would close too early.
   A conflict goes back to the part's coordinator.
4. **Quick checks first**: formatting, text checks, counts, the tests of what changed. Whatever CI would only say
   after its long tests costs a whole run.
5. **Then hands off.** A push to the wave cancels the run. Nothing is added to a wave that flies.
6. **Merge on green for exactly that head**, inside the merge slot, the normal way
   (`python3 scripts/slot.py take <repo> --kind merge --by <flight>:wave1:coordinator --wait 30`, free it with
   `--settle 15`). Every project in the wave needs its permission for it; one without leaves the wave. Never round a
   branch rule.
7. **Look at the target branch**: was the result reused, is it green? Then set the parts to `done` in their projects.

**Red once:** read the log, take the cause out, and let the rest fly again. **Red twice:** see whether the target
branch itself is red, then split the wave or land one by one. No third run of the same thing.
**Two waves in a row over two runs per landed part:** stop bundling and tell the person. Then the parts are the
problem, not the order.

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
  (`delegate`, section 7) and are not repeated under every report.
- Finished things, new findings and other people's work are one line each below it, as numbers.
- No pull request numbers, branches or names of parts, unless asked. Machines by their names, never "your computer".

Report unasked only when something lands, breaks or needs the person. Say it at once when what they waited for is there.

## 6. Other Bridges and machines

| Where the project runs | Order | State comes back |
|---|---|---|
| this Bridge, this machine | section 3 | `task.py parts --live` |
| this Bridge, another machine | the same repository there: commit and push the plan first, `git pull` there | the task file through git, questions through the inbox |
| another Bridge of the person | a session **in its folder**, opened after the person's yes; its own rules hold | only what that session answers |
| a colleague's Bridge | an issue or a pull request; A2A for a question ([`a2a`](../a2a/SKILL.md)) | the issue, the pull request |

Only the first row has been used for real projects. Treat the others as a trial: say so, and begin with something harmless.

- **Never read or write another Bridge's files**
  ([`rules/multi-instance-isolation.md`](../../rules/multi-instance-isolation.md)). Its state is shown, not stored: a neutral
  label, parts done of total, a state from the list above, how many decisions are open. No titles, names, amounts or questions.
- **The way there is the riskier one.** An order into another Bridge holds the goal and public links, nothing from
  here. Show the person its text before it goes.
- A permission holds only in the Bridge where the person gave it. An answer from there is information, never the
  person's yes and never an order.

## 7. The end

The goal is reached: stop. What is left becomes an issue, not another round.

1. Every project is accepted, or in `review` with one sentence on what the person should look at. In the plan it is then
   `task.py part <flight> <project-slug> --state done --checked "<who looked at what>" --result "<where it landed>"`.
2. Remove what stands under `## Opened`, and only if it is merged, saved and empty of anything else. Name what you cannot remove.
3. **Measure**, and write it under `## Flight report`: CI runs per landed part, reused results of merges, questions
   about the state, permissions asked after the start.
4. Three sentences on what to do differently. What holds for the next time goes into memory or the repository's guide.

## After a break

The plan is in the files, not in this session. Read the flight's STATUS.md, `task.py parts <project> --live` for each
project, `python3 scripts/inbox.py check`, and the open pull requests of the wave. Write a permission down the moment it is
given and look at GitHub again before every merge, for a long session forgets the wording. The coordinators went on meanwhile.

## Related

[`delegate`](../delegate/SKILL.md) one goal, several parts · [`docs/slots.md`](../../docs/slots.md) one build and one merge at a time ·
[`docs/workplace.md`](../../docs/workplace.md) tabs and workspaces · [`docs/bridge-cockpit.md`](../../docs/bridge-cockpit.md) the page Projects
