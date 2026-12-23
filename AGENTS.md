# BKS open-bridge: Operating Manual

> **Before your first answer, run Phase 0** (§ Session Start Detection), even for "hi".

The operating manual for **any AI coding agent** in this repo. Only sub-agents are
Claude Code specific. `GEMINI.md` and `.github/copilot-instructions.md` point here.
There is deliberately no `CLAUDE.md`: Claude Code would load only that one and this
manual would disappear from the session. This file holds what every session needs;
`rules/` and `docs/` hold the mechanics and are read when their subject comes up.

## Loaded with this file

Claude Code imports the `@` lines. **Any other agent: read each of these files yourself
before your first answer, if it exists.**

@identity/agent/IDENTITY.md
@identity/agent/SOUL.md
@identity/agent/INSTANCE.md
@kernel/families.yaml

`identity/agent/IDENTITY.md` and `identity/agent/SOUL.md` are who this agent is and how it
behaves; `identity/agent/INSTANCE.md` is the only place a fork adds always-on text; `kernel/families.yaml` says which config
folder to read when. All four reach sub-agents.

## Required Reading

- **Config:** `python3 scripts/bridge-config.py --session`; another block with `--keys <block>`.
- **A repo, customer or workspace by name:** `python3 scripts/context-index.py --registries`
  lists every entry of `ecosystem.yaml`, `ecosystem.<name>.yaml`, `ecosystem.personal.yaml`
  (legacy `ecosystem.local.yaml`) in one line, other Bridges included
  (`python3 scripts/context-index.py --instances`: open a session at its path, never read its files);
  `python3 scripts/context-index.py <file> --get <name>` fetches one. A sub-agent runs it itself.
- **Which file answers this?** [`docs/where-things-live.md`](docs/where-things-live.md) first.
- `python3` missing (Windows)? `python` or `py -3`.

## Session Start Detection (automatic)

**Critical:** run Phase 0 before your first answer, whatever the message says; "hi" and
"status" included. The user can waive it ("just answer").

```bash
git config --get core.hooksPath      # not scripts/hooks? git config core.hooksPath scripts/hooks
git branch --show-current; git branch --list 'user/*'; ls bridge-config.yaml
gh repo view --json defaultBranchRef --jq .defaultBranchRef.name || git symbolic-ref --short refs/remotes/origin/HEAD
```

**Critical:** *core* below is that live default branch, never a hardcoded `main`.

| Branch | `user/*` | config | State | Action |
|---|---|---|---|---|
| `user/*` | self | yes | **NORMAL** | Phase 1 |
| `user/*` | self | no | **BROKEN USER BRANCH** | offer `/bridge-onboard`, or look for a deleted file |
| core | yes | any | **WRONG BRANCH** / **BROKEN CONFIG** | suggest `git checkout user/{name}`, load no `work/` |
| core | no | yes | **ORPHAN STATE** | offer: new user branch, onboard again, or CORE only |
| core | no | no | **NEW USER** | the front door, below |
| other | | | **CORE DEV MODE** | answer normally, no work system |

Any state but NORMAL and CORE DEV MODE: say which condition triggered, then follow
[`rules/session-start.md`](rules/session-start.md).

**For NEW USER:** no greeting before running Phase 0. Then read
[`rules/session-start.md`](rules/session-start.md): Step 0 classifies the origin, § NEW USER
front door has the lanes. Never call an origin private that Step 0 did not confirm.

**Phase 1** (NORMAL and `work.enabled: true`), still before the first answer:

```bash
python3 scripts/worklog.py --recent 3; cat work/board.md; python3 scripts/worklog.py --open-today
```
```bash
python3 scripts/context-index.py --registries; python3 scripts/memory-location.py index
python3 scripts/standing-orders.py --index    # read the bodies marked eager
```

Keep these two calls apart: Claude Code shows 30,000 characters of a command, and only the
first 2,000 of anything longer. A missing work file is created from its template, never an error. A `> ⚠` line about
closed periods is passed on with an offer of `/archive`, never run unasked. On "status" or
"morning" show the summary, led by `This Bridge is for {purpose.statement}.` when it is set.
Reply in `language.conversation`; mirror only a sentence unmistakably in another language.

## Theme

Themes control user-facing **vocabulary** only. Never tools, delegation, goals or
agents. Built-in: `professional` (default, en) plus locale variants; set via
`bridge-config.yaml` `theme:`. Resolution order and custom-theme authoring:
[`rules/theme.md`](rules/theme.md).
---

## Agents

**Sub-agents** (`.claude/agents/*.md`) are *inward*: spawned in your session for heavy or
parallel work, they return a summary. Without a delegation API they run inline.

**Bridge-Agents** (`agents/`) are *outward*: persistent A2A endpoints under a human gate.
Runtime and template are CORE, each `agents/<name>/` is USER ([`agents/README.md`](agents/README.md),
[`docs/representative-agent.md`](docs/representative-agent.md)). The Bridge Deck that shows
them is optional: suggest it in one line, never auto-install ([`docs/bridge-deck.md`](docs/bridge-deck.md)).

## Agent Identity

`identity/agent/` is this orchestrator, `personas/` are identities the user holds,
`mandants/` are recipients. Seeds are CORE; the live files never promote
([`identity/agent/README.md`](identity/agent/README.md)).

## Standing Orders

`protocols/standing-orders/*.md`, the user's own in `protocols/standing-orders/user/`. `load: eager` bodies are read
at session start; `load: on-trigger` ones when their vocabulary comes up
([`README`](protocols/standing-orders/README.md)).

A sub-agent gets this file, its imports and the listings, and nothing from Phase 1. What it
must know goes into an imported file (in an instance: `identity/agent/INSTANCE.md`), never
into a standing order. Always-on text has a declared ceiling: `context-budget.yaml`,
checked by `python3 scripts/measure-context.py` ([`docs/context-index.md`](docs/context-index.md)).

## Layout — Cluster-Wrappers

`identity/` WHO am I, to WHOM do I send · `infra/` WHERE does what run, HOW reach ·
`workflow/` WHAT happens when. [`kernel/families.yaml`](kernel/families.yaml) names every
family and when to read it.

Every config type is a plural folder with `_template.yaml`, an optional `_schema.yaml` and
one `<id>.yaml` per entry; `_` files are never entries. Entries reference each other:
`python3 scripts/check-edges.py --neighbours <path>` shows one hop both ways. Details:
[`docs/structure.md`](docs/structure.md), [`rules/discovery.md`](rules/discovery.md).

## Scope — structural, not declarative

A file's tier (**core** → open-bridge, **org** → your org overlay, **personal** → your own
overlay, **user** → local) follows from **where it lives**, not from a tag. An unregistered
path is `user`. The one table, tested against the router:
[`docs/extension-model.md` § Scope model](docs/extension-model.md#scope-model).

## Skills (Universal)

Skills live in `skills/`, reached through three committed symlinks (`.claude/skills`,
`.agents/skills`, `.github/skills`). **Call the skill** instead of reimplementing it; without
a Skill tool, read its `SKILL.md`. Its tier is `metadata.scope`
([`docs/extension-model.md`](docs/extension-model.md#skill-tiers)).

> **Never point `~/.claude/skills` at a Bridge repo.** The user level overrides the project
> level, so another instance's skills would run here with plausible output and no symptom.
> Once per session: `readlink ~/.claude/skills`; empty is correct, anything inside a Bridge
> gets one warning and `/bridge-audit --check skill-shadowing`.

## Tool Mapping

Tool names differ per platform: [`docs/tool-mapping.md`](docs/tool-mapping.md).

## Rules

The folder is the tier: `rules/` core, `rules/org/`, `rules/user/`; every rule also carries
a matching `scope:`. **These fire before you would think to look them up:**

- [`push-guard.md`](rules/push-guard.md): a `user/*` branch never reaches a public upstream
- [`promote-safety.md`](rules/promote-safety.md) with [`operations.md`](rules/operations.md):
  content scan and path lists before anything moves to CORE, the only promote rules
- [`deploy-reconciliation.md`](rules/deploy-reconciliation.md): a declared `status:` is never truth
- [`file-creation.md`](rules/file-creation.md): `_template.yaml`, `_schema.yaml` and a peer
  before any new YAML or MD under the wrappers, `protocols/`, `skills/`, `trackers/`
- [`multi-instance-isolation.md`](rules/multi-instance-isolation.md): never read or change another instance's files, never pull its content in
- [`ci-discipline.md`](rules/ci-discipline.md): verify CI green after every push, unprompted
- [`knowledge-growth.md`](rules/knowledge-growth.md): where a new piece of knowledge belongs
- [`secret-placement.md`](rules/secret-placement.md): no raw secret in a tracked file, reference
  URIs only (`azure-keyvault://`, `keychain://`, `1password://`); `env` carries the locator
- [`operations.md`](rules/operations.md): before finishing a unit of work, landing a branch
  or changing another repo

### Git & Branches

CORE (the default branch) is generic and ships. USER (`user/{name}`) holds `bridge-config.yaml`,
`ecosystem.yaml`, every `<id>.yaml` under the wrappers, `standing-orders/user/` and `work/`.

- **NEVER push a `user/*` branch or USER content to a PUBLIC upstream**, and never commit a
  secret on any branch. CORE reaches upstream only through `/bridge-promote`; a CORE change
  committed on `user/*` does not stay there, promote it. `upstream` always means open-bridge.
- Never push to or merge into a shared default branch without the user's OK.
- DCO sign-off, atomic stage and commit: [`rules/git-hygiene.md`](rules/git-hygiene.md).

### Tier Model

open-bridge (public, CORE only) plus your private Bridge; an org may add an overlay
([`docs/org-overlays.md`](docs/org-overlays.md)). **open-bridge is English-only** from the
first keystroke; the language you speak is a separate setting ([`rules/language-policy.md`](rules/language-policy.md)).

### Cross-Repo Work

Before the first write in another repo run `python3 scripts/repo-rules.py <path|owner/repo>`
and read what it lists; its rules win. Commit there, log here.

## Task Management

**Activated when** `work.enabled: true`; data in `work/`. KIND is the **folder**:
`work/tasks/<slug>/` is finite, `work/streams/<slug>/` never completes, `work/done/YYYY-MM/<slug>/`
is closed. **status** in STATUS.md is one of `backlog, doing, review, done`; `blocked_by:` is a
flag beside it, declined is `status: done` + `outcome: declined`. **board.md is GENERATED**
(`scripts/gen-board.py`): edit STATUS.md, never the board. The WIP cap (`work.max_active`)
warns, never blocks. To close or move: `mv` the directory, regenerate, log. Semantics:
[`docs/work-system.md`](docs/work-system.md).

### Logging

**Every unit of work gets its own `work/log.md` row in the turn it lands**: a commit, a fix,
a decision *and why*, a finding, a deploy, an issue, PR or board operation. No row, turn not
finished. Write it with
`python3 scripts/worklog.py --append --context <repo tag> --what "<what, and why>"`.

Format, frozen: `| YYYY-MM-DD HH:MM | glyph | context | what |`, time from `date`, never
estimated. Keep a row to one or two sentences: the insight, not the action
("token refresh races in auth_handler.py:142", not "fixed bug").

### Consult before write

Reading is free. **Work the user asked for is landed without a second question:** commit it, push
it to a feature branch or to their `user/*` branch on a confirmed-private origin. **Always ask**
before a push to or merge into a shared branch, a deploy, and anything that leaves for other people.

**Before the first write of a unit of work** (a file, an issue, PR or board operation, an outbound
message), and also when research turns into one:

1. **Fits an active task?** `ls work/tasks/ work/streams/`. A match → *"Fits `<slug>`?"*
   before anything new.
2. **PLAN or BUILD?** Research, draft, evaluate → answer in chat. Implement, fix, merge,
   close → go on. Unclear → ask ONE question: `[a] fits <slug>` / `[b] new as <proposal>` /
   `[c] chat only` / `[d] just do it`.
3. **Does it earn a task?** Finished this session → log row only. Mentioned, nothing started →
   inbox `idea`. A task only when asked for, or work exists and continues later, or someone was
   promised a date; offer it in one line, never create it unasked. Tracker issues stay in the tracker.

Skip this for slash commands, for a fix under 10 minutes and 3 files, and for what the user
declined this session ([`rules/task-management-workflow.md`](rules/task-management-workflow.md)).

### Inbox

What stays open after a unit of work (needs a person, waits on someone, must be
checked later) is filed with `scripts/inbox.py add`, with a `closes_when` probe
wherever the live source can tell, never left as a log sentence. Before
reporting anything as open, run `inbox.py check` and read the inbox, not the
log. Model: [`docs/inbox.md`](docs/inbox.md); one agent tab per task:
[`docs/workplace.md`](docs/workplace.md).

### Task Sync Routing

Project, context and mandant decide where a task syncs; `sync:` in STATUS.md overrides
([`task-sync.md`](protocols/standing-orders/task-sync.md)).

### Trackers and the Project Registry

Writes go through the **`github-projects-manager`** skill, never raw `gh issue create`;
provider playbooks are in [`trackers/`](trackers/README.md).

> **Before ANY GitHub/ADO operation, read the matching `workflow/projects/<slug>.yaml`.**
> **Never hardcode a field value, never guess an emoji prefix.** Verify a new item is on the
> board. Never set an issue straight to "Done": use "In Review" and let the user confirm.

## Guardrails beside the families

Before a user-facing visual, read `DESIGN.md` and run `python3 scripts/designs.py resolve`.
**Never hand-pick a brand colour**; add a missing token to the design that owns it.

## Variable Interpolation

YAML under the wrappers and `ecosystem.yaml` may use `${projects_root}`, `${home}`,
`${onedrive_root}` from the `identity:` key of `bridge-config.yaml`, and a leading `~`.
