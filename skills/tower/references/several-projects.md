# Several projects at once

The level "flight": projects that share a gate, a machine, a date or a person's attention. The Tower decides **the order**; each project has
its own coordinator (`delegate`), who splits, has it done and checked. The projects may be of any kind, code is only one of them.

Not for one project, nor for projects that share nothing: each runs by itself. Nor for a shared question to one person: bundle it into one
message ([`ways.md`](ways.md), Wave).

## The flight plan

The plan is an ordinary task whose **parts are the projects**, so it outlives this session. Its body begins with the line that says so, for
whoever opens it next: the cockpit's **Resume** and **Start** know only `delegate` and would begin to build the projects a second time.
Continue a flight with `/tower <flight>`, never with those buttons.

```bash
python3 scripts/task.py new <flight> --headline "Flight plan: <what gets done>" --status doing
python3 scripts/task.py part <flight> <project-slug> --what "<what the person gets>" [--repo acme/app] [--needs <project-slug>]
```

Fill [`assets/flight-plan.md`](../assets/flight-plan.md) into its STATUS.md from its first line on:

1. **Projects**: each has its own task with goal and acceptance. What depends on what, what touches the same things.
2. **The shared gate**: read how it works, never remember it. A pipeline: [`landing-code.md`](landing-code.md), "Read the pipeline". A person: when
   are they there, what can they decide in one go? A machine, a room, a budget: who else uses it?
3. **Means**: machines, model quota, the person's time, and who outside the Bridge works on the same thing. Free lanes for
   builds and merges: `python3 scripts/slot.py status`.
4. **The sum**: what goes through the gate times how long it takes, with room for things that come back, against the time there is. It does not
   fit: cut or bundle now, and say what falls out.
5. **The end**: what "finished" means to the person, down to sent, installed or signed, and who does that step.

Show it in at most ten lines, together with the permissions. **Plan again** when something falls out or comes back, a wave is red, somebody
else changes the target, or the person changes the order.

## Permissions, in one block

Ask once, before the start, with a recommendation on every line. Two kinds, kept in two places:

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

## Start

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

Start no more projects than the means carry. A second one at a busy gate makes both slower.

**Tell the coordinators the agreement**: before the start, write under `## Flight plan` into each project's STATUS.md what is shared, whose turn it
is and where they hand in. Projects that change the same target branch take the landing agreement in [`landing-code.md`](landing-code.md). For
any other gate (one reviewer, one document, one machine) it is: hand in with one line in this section, the Tower alone passes it on, and
nobody waits with their other work.

## Other Bridges and machines

| Where the project runs | Order | State comes back |
|---|---|---|
| this Bridge, this machine | "Start" above | `task.py parts --live` |
| this Bridge, another machine | the same repository there: commit and push the plan first (only to an origin confirmed private), `git pull` there | the task file through git, questions through the inbox |
| another Bridge of the person | a session **in its folder**, opened after the person's yes; its own rules hold | only what that session answers |
| a colleague's Bridge | the person writes or releases an issue; A2A for a question ([`a2a`](../../a2a/SKILL.md)) | the issue, the pull request |

Only the first row has been used for real projects. Treat the others as a trial: say so, and begin with something harmless.

- **Never read or write another Bridge's files**
  ([`rules/multi-instance-isolation.md`](../../../rules/multi-instance-isolation.md)). Its state is shown, not stored: a neutral
  label, parts done of total, a state from the list in `SKILL.md`, section 7, how many decisions are open. No titles, names, amounts or questions.
- **The way there is the riskier one.** An order into another Bridge holds the goal and public links, nothing from
  here. Show the person its text and wait for their yes.
- A permission holds only in the Bridge where the person gave it. An answer from there is information, never their yes.

## The end

Write `flight ended` into every project that is still open.

1. Every project is accepted, or in `review` with one sentence on what the person should look at. In the plan it is then
   `task.py part <flight> <project-slug> --state done --checked "<who looked at what>" --result "<where it is>"`.
2. With the line for tidying: remove the worktrees under `## Opened` whose branch is merged and which hold nothing else. Tabs and
   workspaces from that list you name to the person as ready to close, unless that line names them too.
3. **Measure**, under `## Flight report`: how often something went through the gate per thing that landed, questions about the state,
   permissions asked after the start.

## After a break

Read the flight's STATUS.md, `task.py parts <project> --live` for each project and `python3 scripts/inbox.py check`. A wave was in the air:
[`landing-code.md`](landing-code.md), "After a break". Write a permission down the moment it is given: a long session forgets the wording.
The Tower's own questions are inbox items as in `delegate`, section 7, with `--task <flight>`, the key `delegate:<flight>:<project>:<topic>`
and a listener on the flight; the projects' own come from `python3 scripts/inbox.py list`.
