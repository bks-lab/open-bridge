---
name: repo-readiness
description: >-
  Finds what an agent is missing to work in a repository on its own and writes it
  with you: a `verify` skill that proves a change in the running program, then the
  principles to check a proposal against (security model, product, design).
  Trigger: "/repo-readiness", "repo readiness", "verify skill", "threat model",
  "make this repo ready for agents".
metadata:
  scope: core
---

# Repo Readiness

An agent that cannot check its own work hands every check to the person. Two
things are usually missing. A test suite covers what somebody thought of; it does
not start the program and look. And nothing says what the owner would turn down,
so the agent proposes it. Without a security model it assumes the worst case and
adds locks nobody asked for.

This skill writes both down in the repository itself, so that every session and
every colleague gets them, not only this Bridge.

| Order | Piece | Pays off when | Template |
|---|---|---|---|
| 1 | verify skill | there is a program to run | [`verify-skill.md`](assets/verify-skill.md) |
| 2 | security model | it holds data, rights or secrets, or talks to somebody else | [`security-model.md`](assets/security-model.md) |
| 3 | product principles | the owner keeps turning down features that people or agents propose | [`product.md`](assets/product.md) |
| 4 | design principles | people see it or type into it: pages, commands, messages | [`design.md`](assets/design.md) |

One piece at a time, one pull request each. Stop when the next one does not pay off.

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
`unknown` is not `missing`: say so and do not offer that piece. The scan goes by
file names, and by the headings of files whose name is used for something else too
(`SECURITY.md`, `architecture.md`, `DESIGN.md`). It does not see principles in a
README or in another language. Look before you offer: a link may be all that is missing.

A missing piece is an offer, not a defect. Offer only what pays off by the table
above. In a repository the user does not own or maintain it is a proposal to its owners.

## 2. Read before writing

- the repository's own rules: `python3 scripts/repo-rules.py <repo>`,
- how it is started and tested: README, development guide, package scripts, CI,
- what people check by hand today: test playbooks, pull request templates, the
  memory and log entries of this Bridge about bugs the tests did not catch. A rule
  such as "try it in the real app first" belongs in the repository, not in one
  person's memory,
- for the principles: what the owner decided before, and why. Issues closed as not
  planned, unmerged pull requests, review comments, decision records.

## 3. Draft

### The verify skill

Copy [`assets/verify-skill.md`](assets/verify-skill.md) to
`.claude/skills/verify/SKILL.md` in the repository (where its agents already look
for skills, if that is another folder) and fill every part in angle brackets. A
monorepo gets one per program, in the program's folder.

- Real commands only. Each one is run in step 4.
- Short: what an agent cannot find out itself. It knows how to click a button.
- Local or test data only, and never a step that touches production.
- Two sessions may verify at the same time: own port, own store, own build.

### A principle file

| Template | Goes to | If the repository already has |
|---|---|---|
| `security-model.md` | `docs/security-model.md` | a `SECURITY.md`: it stays the way to report a vulnerability, link both ways |
| `product.md` | `docs/product.md` | a vision document: extend that one |
| `design.md` | `docs/design-principles.md` | a `DESIGN.md`: see below |

**Facts come from the code and the documents, decisions from the owner.** What a
check enforces, who can reach what, which commands exist: read it and name the
place. What is worth protecting, which risk is acceptable, what the product will
never do: propose it, start the line with `open:` and ask. The answer removes the
`open:`. Ask the questions first that decide the most proposals, five at most.

- **Never invent a security promise.** `Held by` names a check you have read, else it
  says `agreement` or `nothing`. A risk is accepted only when the owner or a document
  of theirs says so. An agent that accepts a risk itself switches off its next review.
- **An open weakness does not belong in the file.** What can be exploited today goes
  to the owner the way `SECURITY.md` says, never into a public document.
- **Decisions, not slogans.** "Not X, because Y", with a real case. "Secure" and
  "user friendly" decide nothing. Delete a line that no proposal could break.
- **One screen each.** Leave out a section with nothing to say.
- **Make it found.** One line in the file agents read first (AGENTS.md or CLAUDE.md):
  "Before you propose a change, check it against `docs/security-model.md`."

**`DESIGN.md` is taken.** In a Bridge and in many website repositories that name holds
brand tokens: colours, type and spacing in the front matter. `scripts/designs.py`
takes the nearest `DESIGN.md` above an output file as its brand, one in `docs/` too.
Principles in a new file of that name would give the pages made there a brand without
colours. Tokens say which blue, principles say what happens before something is deleted.
If there is a `DESIGN.md` with tokens, link it from `docs/design-principles.md`, or add
the principles to it as one section "How it looks, feels and behaves". Never copy a
colour value into the principles.

## 4. Try it

### The verify skill

Follow the draft from the first line to the last, on a copy of the repository, as
if you had not written it. Fix what is wrong or missing, then run the changed part
again. An untried verify skill is worse than none: the next agent trusts it.

Undo what the trial left behind, and stop only what you started.

### A principle file

1. Pick two or three real proposals from the repository's past whose outcome is known:
   a closed issue, a declined pull request, a review argument. At least one the owner
   turned down, cut back, or let through against a worry. None there: ask the owner.
2. Write each down as it was proposed, without the outcome. If a line of the draft
   repeats the outcome of a case, pick another case.
3. Give a fresh sub-agent the draft and the proposals, and a second one the proposals
   alone. Neither sees the repository. Each answers: do it, do it changed, or drop it.
   The first also names the line that decided, and what was unclear.
4. Compare both with what the owner decided. The file earns its place where the first
   agent is right and the second is not. Where the first is wrong, change the line that
   misled it or add the missing one, then try again with a case you have not used.

Without sub-agents, use new sessions that get only these files.

## 5. Hand over

A branch and a pull request by the repository's own rules, in its language. The
body names what the trial ran, what it found and what stayed unchecked, and every
line that is still `open:`. While there is one, the file's state is `draft`. The merge
is the owner's decision. If the user says no, note it with the repository's entry
in the registry or in memory, and do not offer it again.
