---
name: repo-readiness
description: >-
  Finds what an agent is missing to work in a repository on its own, first of all
  a `verify` skill that proves a change in the running program, and writes it with
  you: scan, draft, a real trial run, pull request. Trigger: "/repo-readiness",
  "repo readiness", "verify skill", "make this repo ready for agents".
metadata:
  scope: core
---

# Repo Readiness

An agent that cannot check its own work hands every check to the person. A test
suite covers what somebody thought of; it does not start the program and look.
This skill gives a repository the instructions for that, in the repository
itself, so that every session and every colleague gets them, not only this Bridge.

## Arguments

| Argument | Effect |
|---|---|
| `<path \| owner/repo> [...]` | Scan these repositories and go on with the one the user picks |
| `(none)` | The repository the session works in, else the repositories `work/log.md` names in the last 14 days |
| `--scan` | Only the scan, write nothing |

## 1. Scan

```bash
python3 scripts/repo-rules.py --readiness <path|owner/repo> [...]
```

Local paths come from the registries (`python3 scripts/context-index.py --registries`).
`unknown` is not `missing`: say so and do not offer anything.

A missing piece is an offer, not a defect. Leave out a repository without a
program to run (notes, a wiki, plain configuration), and one the user does not own
or maintain: there it is a proposal to its owners.

## 2. Read before writing

- the repository's own rules: `python3 scripts/repo-rules.py <repo>`,
- how it is started and tested: README, development guide, package scripts, CI,
- what people check by hand today: test playbooks, pull request templates, the
  memory and log entries of this Bridge about bugs the tests did not catch. A rule
  such as "try it in the real app first" belongs in the repository, not in one
  person's memory.

## 3. Draft

Copy [`assets/verify-skill.md`](assets/verify-skill.md) to
`.claude/skills/verify/SKILL.md` in the repository (where its agents already look
for skills, if that is another folder) and fill every part in angle brackets. A
monorepo gets one per program, in the program's folder.

- Real commands only. Each one was run in step 4.
- Short: what an agent cannot find out itself. It knows how to click a button.
- Local or test data only, and never a step that touches production.
- Two sessions may verify at the same time: own port, own store, own build.

## 4. Try it

Follow the draft from the first line to the last, on a copy of the repository, as
if you had not written it. Fix what is wrong or missing, then run the changed part
again. An untried verify skill is worse than none: the next agent trusts it.

Undo what the trial left behind, and stop only what you started.

## 5. Hand over

A branch and a pull request by the repository's own rules, in its language. The
body names what the trial ran, what it found and what stayed unchecked. The merge
is the owner's decision. If the user says no, note it with the repository's entry
in the registry or in memory, and do not offer it again.
