---
summary: "The data model of a Bridge on one page: which data is core, per organisation and per user, which objects live in each island, how they reference each other, where each one is stored, and what a session reads when."
type: reference
last_updated: 2026-09-25
related:
  - docs/data-model.yaml
  - docs/structure.md
  - docs/extension-model.md
  - docs/org-overlays.md
  - docs/context-index.md
  - context-budget.yaml
  - rules/secret-placement.md
---

# Data model

The layout of a Bridge is described in four places, each from its own angle:
[`structure.md`](structure.md) (the tree), [`extension-model.md`](extension-model.md)
(CORE and USER), [`org-overlays.md`](org-overlays.md) (the organisation layer) and
[`context-index.md`](context-index.md) (what a session reads first). This page is
the one picture across all four, for anyone about to add an object type or trying
to see where a piece of data belongs.

It answers four questions: which data is core, which is per organisation and which
is per user; which objects live in each of those islands; how they reference each
other; and in which kind of store each one lives. The tables below are generated
from [`data-model.yaml`](data-model.yaml), and `python3 scripts/data-model.py`
holds that file to the tree: every config family the tree has appears in it
exactly once.

## Three islands

| Island | Where it lives | What it holds |
|---|---|---|
| **core** | `bks-lab/open-bridge`, the default branch | Templates, schemas, skills, rules, docs and scripts. Ships to every instance. |
| **org** | an organisation's overlay repository | Shared contexts, project boards, recipient groups, org skills and rules, an ecosystem fragment. Materialized into each member's instance. |
| **user** | the instance's `user/<name>` branch, on a private origin | Every entry under the cluster wrappers, `work/`, `bridge-config.yaml`, the registry. Never reaches a public upstream. |

Which island a file belongs to is decided by where it lives, not by a tag you can
forget: the folder, the `_` prefix of templates and schemas, and a `scope:` field
only where a folder cannot say it (skills, rules, sub-agents). The rules are in
`AGENTS.md`, section "Scope: structural, not declarative".

## How data moves between the islands

```mermaid
%%{init: {'theme': 'dark'}}%%
flowchart LR
  core["core<br>open-bridge"]
  org["org<br>overlay repository"]
  user["user<br>your instance"]
  secrets["secret stores<br>keychain, keepass,<br>1password, azure-keyvault"]
  local["outside git<br>.bridge/ caches, imports/"]
  core -- "merge upstream, or the daily guarded auto-merge" --> user
  org -- "/overlay sync, or the daily auto-sync" --> user
  user -- "/promote, /contribute: scope core" --> core
  user -- "/promote: scope org" --> org
  user -. "reference URI only" .-> secrets
  user -. "clones and caches" .-> local
```

- **core to user.** `git merge upstream/main`, or `scripts/upstream-autoupdate.sh`
  as a daily job that merges only when a clean tree and a conflict-free
  `git merge-tree` allow it.
- **org to user.** `scripts/overlay.py sync`, or `scripts/overlay-autosync.sh`
  unattended: configuration and updates to files already accepted are applied, a
  behavioural file arriving for the first time waits for one explicit yes
  (unless the subscription sets `materialize.unattended_accept`), and a
  conflict with a local edit or a deletion holds the overlay for a person.
- **user to core or org.** `/promote` and `/contribute` route every file by its
  island, through a content scan that refuses personal data
  (`rules/promote-safety.md`).
- **secrets.** An entry holds a reference URI, never a value
  (`rules/secret-placement.md`). The value stays in its store.

## What a session reads, and when

A session does not read the whole tree. It reads a small, measured set before its
first answer, and opens everything else when the work names it. The ring in the
concept section of the [landing page](https://bks-lab.github.io/open-bridge/#concept)
draws exactly this, from the same file as the tables below:

1. **The centre** is the session.
2. **The first ring** is what every session reads before its first answer. Its size
   has a declared ceiling in `context-budget.yaml`, enforced by
   `scripts/measure-context.py`.
3. **The second ring** holds the config families, one dot each. A filled dot means
   something of that family is read at session start (a listing, an index, a slice);
   a hollow dot means it is opened when the work names it.
   `scripts/check-reachability.py` makes sure every family is at least named where
   a session will see it, so "when named" never turns into "never".
4. **Beyond it** are the references between entries (`persona_ref`, `context_ref`,
   `remote_ref` and the rest), the path the agent walks after the first hop.
   `scripts/check-edges.py` holds each one to resolving: a path by its shape, an id
   (`footer: studio`) by the `key → <wrapper>/<family>/` declarations under
   `references:` in `docs/data-model.yaml`.
5. **Outside the dashed line** is what never enters git: secret stores and object
   stores, reached by URI, and local caches. Why content that is not
   configuration gets a store of its own: [`object-store.md`](object-store.md).

## The tables

<!-- data-model:table:start (generated by scripts/data-model.py from docs/data-model.yaml; edit the yaml, then run it with --write) -->
#### Read before the first answer

| Item | What it is |
|---|---|
| AGENTS.md | The operating manual and the entry file: Claude Code loads it directly, other tools read it as text. |
| SOUL/IDENTITY | identity/agent/SOUL.md and IDENTITY.md, imported by AGENTS.md once onboarding has created them. |
| family index | kernel/families.yaml: which config folder to read when, generated from this file and imported by AGENTS.md. |
| config slice | `python3 scripts/bridge-config.py --session`: the six bridge-config.yaml blocks a session needs; the others are read by the skill that owns them. |
| registry card | `python3 scripts/context-index.py --registries`: the settings plus one line per entry of ecosystem.yaml and every ecosystem.<name>.yaml, then one line per Bridge in infra/instances/; an entry itself comes with `<file> --get <name>` (docs/context-index.md). |
| order index | `python3 scripts/standing-orders.py --index`, plus the bodies of the orders marked `load: eager`. |
| log + board | `python3 scripts/worklog.py --recent 3` and work/board.md, never the whole log. |
| skill list | Name and description of every skill, injected by the harness (measured as listing:skills). |
| agent list | Name and description of every sub-agent, injected by the harness (measured as listing:agents). |

#### The config families

| Family | One entry is | Island | Lives in | References | Written by | Read |
|---|---|---|---|---|---|---|
| `identity/accounts/` | a cloud tenant, subscription or secret-store reference | core: template, schema; user: entries | open-bridge (CORE)<br>instance data | `persona_ref` → identity/personas/<br>`*_ref` → a secret store, by URI | a person; onboarding may suggest the first | when named |
| `identity/agent/` | this orchestrator's own name, role and voice | core: templates, soul deck; user: SOUL.md, IDENTITY.md, INSTANCE.md | open-bridge (CORE)<br>your user branch | none | onboarding seeds it; accepted /bridge-learn lessons fold into SOUL.md | at session start |
| `identity/contracts/` | a recurring obligation the user holds: utility, telco, insurance, subscription | core: template, schema; user: entries | open-bridge (CORE)<br>your user branch | `delivery_address_ref` → identity/personas/ | a person | when named |
| `identity/designs/` | a brand a generated visual can wear: colours, type and shapes, in the DESIGN.md format | core: template, schema; user: entries; org: an organisation's brand via an overlay | open-bridge (CORE)<br>instance data<br>org overlay | none | a person; contexts, personas and themes point at it (design_ref, branding.design), scripts/designs.py resolves it | when named |
| `identity/mail-footers/` | how a drafted mail is signed: contact block, badges, cards, a dated notice, small print | core: template, schema; user: entries; org: a shared team footer via an overlay | open-bridge (CORE)<br>instance data<br>org overlay | `persona_ref` → identity/personas/<br>`extends` → identity/mail-footers/ | a person (skills/mail-draft reads and renders it) | when named |
| `identity/mandants/` | a group that receives outgoing messages | core: template, schema; user: entries; org: a shared group via scope | open-bridge (CORE)<br>instance data | `context_ref` → workflow/contexts/<br>`mail_profile` → workflow/mail-profiles/ | /mandants | when named |
| `identity/personas/` | an identity the user holds: signature, tax data, filing paths | core: template, schema; user: entries | open-bridge (CORE)<br>instance data | `mandant_refs` → identity/mandants/<br>`design_ref` → identity/designs/ | a person; onboarding may seed the first | when named |
| `identity/vehicles/` | a vehicle the user owns or leases, and the persona that bears it | core: template, schema; user: entries | open-bridge (CORE)<br>your user branch | `persona` → identity/personas/<br>`refs` → identity/contracts/ | a person | when named |
| `infra/backups/` | what is backed up where, and whether it is fresh | core: template, schema; user: topology.yaml, _state.yaml | open-bridge (CORE)<br>your user branch | `remote_ref` → infra/remotes/ | topology by a person; _state.yaml only by the backup executor an instance brings | when named |
| `infra/channels/` | an outbound transport: mail, chat, bot, digest | core: template, schema; user: entries | open-bridge (CORE)<br>your user branch | `runtime.remote` → infra/remotes/ | /channel | when named |
| `infra/instances/` | another Bridge this one should know about | core: template, schema; user: entries | open-bridge (CORE)<br>your user branch | `location.host` → infra/remotes/<br>`promote_config_ref` → bridge-config.yaml upstreams | a person; the overlay engine keeps subscribes_overlays current | when named |
| `infra/remotes/` | a machine: ssh, wake, services | core: template, schema; user: entries | open-bridge (CORE)<br>instance data | `layout_ref` → infra/backups/ | /remote | when named |
| `infra/secret-stores/` | where a secret lives, who reaches it, which kind belongs in it | core: template, schema; user: entries | open-bridge (CORE)<br>your user branch | `unlock.password_ref` → another store, by URI<br>`remote_ref` → infra/remotes/<br>`account_ref` → identity/accounts/ | /secrets | when named |
| `infra/a2a-peers/` | another Bridge or A2A agent this one may ask: card URL, auth, token reference | core: template, schema; user: entries; org: members' endpoints | open-bridge (CORE)<br>your user branch<br>org overlay | `credential_ref` → a secret store, by URI | /a2a | when named |
| `infra/a2a-brokers/` | a relay this Bridge reaches A2A peers through: address, client script, own name there, identity references | core: template, schema; user: entries; org: a team's broker | open-bridge (CORE)<br>your user branch<br>org overlay | `credentials.*` → a secret store, by URI<br>`client` → a skill's script | the broker's client skill | when named |
| `infra/data-rooms/` | a web address where documents are kept for a circle of people, behind its own sign-in | core: template, schema; user: entries; org: a team's rooms | open-bridge (CORE)<br>your user branch<br>org overlay | `account_ref` → identity/accounts/ | a person; the cockpit and scripts/data-rooms.py read it | when named |
| `infra/object-stores/` | where content that is not configuration lives, who reaches it, which class belongs in it | core: template, schema; user: entries | open-bridge (CORE)<br>your user branch | `credentials.*_ref` → a secret store, by URI<br>`reachable_from.machines` → infra/remotes/ | a person; /object-store reads it | when named |
| `infra/transcriptions/` | where recordings become transcripts, and where those land | core: template, schema; user: topology.yaml | open-bridge (CORE)<br>your user branch | `worker host` → infra/remotes/ | the meeting-transcription skill | when named |
| `infra/utilities/` | a supply connection at a location: power, gas, water, heat | core: template; user: entries | open-bridge (CORE)<br>your user branch | `portal_password_ref` → a secret store, by URI | a person | when named |
| `workflow/briefings/` | one briefing a person can ask for: its sections, sources, queries and inbox rules | core: template, schema; user: entries; org: a shared profile via an overlay | open-bridge (CORE)<br>your user branch<br>org overlay | `account_ref` → identity/accounts/<br>`github-board boards` → workflow/projects/ | a person (scripts/briefing.py reads and runs it) | when named |
| `workflow/calendars/` | a scheduled outbound action: what, to whom, when | core: template, schema; user: entries.yaml | open-bridge (CORE)<br>instance data | `recipients` → identity/mandants/ | /calendar | when named |
| `workflow/contexts/` | where a piece of work gets documented | core: template, schema; user: entries; org: shared contexts via scope | open-bridge (CORE)<br>instance data<br>org overlay | `persona_ref` → identity/personas/<br>`design_ref` → identity/designs/ | a person, or an org overlay | when named |
| `workflow/mail-profiles/` | an occasion for mail: footer, theme, greeting, snippets, attachments, client, who it applies to | core: template, schema; user: entries; org: a shared format via an overlay | open-bridge (CORE)<br>your user branch<br>org overlay | `footer` → identity/mail-footers/<br>`persona_ref` → identity/personas/<br>`extends` → workflow/mail-profiles/<br>`applies_to.mandants` → identity/mandants/ | a person (skills/mail-draft selects and applies it) | when named |
| `workflow/meetings/` | a recurring meeting series: cadence, meeting folders, wiki protocol target | core: template, schema; user: entries | open-bridge (CORE)<br>your user branch | `followup_skill` → skills/<br>`outputs.distribution.mandant` → identity/mandants/ | a person; /debrief and /briefing read it | when named |
| `workflow/projects/` | a board's field values and state map, read before any tracker call | core: template, schema; user or org: entries | open-bridge (CORE)<br>instance data<br>org overlay | `context_ref` → workflow/contexts/<br>`mandant_ref` → identity/mandants/ | a person, or an org overlay; board items only through github-projects-manager | when named |
| `workflow/ai-services/` | which AI provider and model one consumer uses (briefing chat, task review, triage, a worker) | core: template, schema; user: entries | open-bridge (CORE)<br>your user branch | none | a person | when named |
| `workflow/cockpit-presets/` | a preset of the cockpit's Features area: a named set of feature switches one click applies | core: template, schema; user or org: entries | open-bridge (CORE)<br>your user branch<br>org overlay | none | a person, or an org overlay; the cockpit only reads it, its switches go to .bridge/cockpit/features.json | when named |
| `workflow/cost-centers/` | one project whose costs are gathered across accounts (the cost card's Project filter) | core: template, schema; user: entries; org: a shared project via scope | open-bridge (CORE)<br>your user branch | `sources` → entries of the cost file (identity/accounts/, identity/contracts/)<br>`persona_ref` → identity/personas/<br>`mandant_ref` → identity/mandants/ | a person | when named |
| `workflow/workloads/` | one declared run on one machine | core: template, schema, contract tests; user: entries | open-bridge (CORE)<br>your user branch | `placement.host` → infra/remotes/<br>`persona_ref` → identity/personas/<br>`response.recipients` → identity/mandants/<br>`response.notify_via` → infra/channels/ | /workload | when named |
| `workflow/workspaces/` | a named binding of code repos and config overlays | core: template, schema; user: entries | open-bridge (CORE)<br>your user branch<br>outside git | `overlays` → overlays.lock.yaml<br>`repos` → a code repository, cloned under .bridge/ | /workspace (scripts/workspace.py) | when named |
| `rules/` | a guardrail, tiered by folder | core: rules/*.md; org: rules/org/; user: rules/user/ | open-bridge (CORE)<br>org overlay<br>your user branch | none | a person; scripts/validate-bridge.py holds each rule's scope to its folder | at session start |
| `protocols/standing-orders/` | an always-on rule, loaded while task management is enabled | core: *.md; user: user/ | open-bridge (CORE)<br>your user branch | none | a person | at session start |
| `skills/` | a packaged procedure: SKILL.md plus its references/ | any tier, set by metadata.scope | open-bridge (CORE)<br>org overlay<br>your user branch | none | a person or an agent; scripts/validate-skill-scope.py holds the tier | at session start |
| `trackers/` | a provider playbook that normalizes a tracker's output | core only; per-instance settings live in bridge-config.yaml | open-bridge (CORE) | none | CORE maintainers | when named |
| `themes/` | a vocabulary set for user-facing words | core: the built-ins; user: a custom theme | open-bridge (CORE)<br>your user branch | none | a person | when named |
| `.claude/agents/` | a sub-agent, spawned inside a session for heavy or parallel work | any tier, set by scope | open-bridge (CORE)<br>your user branch | none | a person | at session start |
| `mods/` | a Claude Code mod: a plugin with function hooks, Claude Code only | core: README.md, the marketplace file and each shipped mod; user: .claude/mods/ | open-bridge (CORE)<br>your user branch | none | CORE maintainers; scripts/categorize-commits.py enumerates the shipped mods | when named |
| `work/` | the work system: tasks, streams, log, board, memory | user, the whole folder | your user branch | none | scripts/worklog.py, scripts/gen-board.py, scripts/inbox.py (work/inbox/), and the skills that write a STATUS.md | at session start |
| `docs/` | a stand-alone guide: mechanics, models and how-tos the routes point at | core: docs/*; user: docs/user/; org: docs/org/; personal: docs/personal/ (the folder is the tier, as in rules/) | open-bridge (CORE)<br>your user branch<br>org overlay | none | CORE maintainers; an instance writes only docs/user/; kernel/families.yaml is generated by scripts/data-model.py | when named |
| `kernel/` | the kernel: the manifest of every file a session reads before its first answer, and the family index every session imports | core, enumerated: only the files the router names ship (kernel/manifest.yaml); never an instance file | open-bridge (CORE) | none | CORE maintainers; held to the tree by scripts/check-kernel.py (docs/kernel.md) | at session start |

#### Beside the families

| File | What it is | Island | Lives in |
|---|---|---|---|
| `bridge-config.yaml` | the instance's settings; a session reads six of its blocks | user | instance data |
| `ecosystem.yaml` | the repo registry, read as a card with one entry on demand | user | instance data |
| `ecosystem.<name>.yaml` | a registry fragment, for example an organisation's, indexed at session start like ecosystem.yaml | org or user | instance data<br>org overlay |
| `overlays.lock.yaml` | which overlay files were materialized, at which revision | user | instance data |
| `context-budget.yaml` | the declared ceiling for what every session reads | core | open-bridge (CORE) |
| `context-budget.user.yaml` | an instance's own caps for its own always-on files | user | instance data |
| `DESIGN.md` | the design tokens every generated visual reads | core | open-bridge (CORE) |
| `.bridge/` | the overlay cache, the workspace clones and the object read cache | user | outside git |
| `imports/` | incoming files before they are filed | user | outside git |
| `object://<store>/<key>` | content that is not configuration: recordings, filed documents, exports | user | an object store |

#### The stores

| Lives in | Meaning |
|---|---|
| open-bridge (CORE) | Tracked in open-bridge and shipped to every instance on the next merge. |
| your user branch | Tracked on the instance's own user/* branch, which only ever goes to a private origin (rules/push-guard.md). |
| instance data | Personal or instance-specific data. Ignored by the shipped .gitignore for every clone; a private origin re-allows it by writing negation files (scripts/user-data.py arm), then commits it with the rest of your work. |
| org overlay | Materialized from an organisation's overlay repository and recorded in overlays.lock.yaml (docs/org-overlays.md). |
| outside git | Never in a repository: a secret store reached by URI (rules/secret-placement.md), or a local cache or clone under .bridge/. |
| an object store | Never in a repository: bytes an entry reaches by an object:// reference, through a declaration in infra/object-stores/ (docs/object-store.md). A local directory can be one. |
<!-- data-model:table:end -->

## Adding an object type

1. Create the family folder with its `_template.yaml` (and `_schema.yaml` where
   entries are validated), following `rules/file-creation.md`.
2. Describe it in `docs/data-model.yaml`. A row under `identity/`, `infra/` or
   `workflow/` also carries `route:`, the "read it when ..." line a session sees,
   plus any guardrail that must hold before the folder is opened; `skill:` and
   `guide:` are optional and must resolve. A family only your instance has goes into
   `work/data-model.yaml` instead, in the same shape and without the need for a
   `route:`: `work/` is USER by folder, so the row never promotes and a fork can
   describe its own families without touching a CORE file. Name such a family in
   `identity/agent/INSTANCE.md`, which every session loads.
3. Run `python3 scripts/data-model.py --write` to regenerate the tables, the ring
   and [`kernel/families.yaml`](../kernel/families.yaml), the family index `AGENTS.md` imports, so every
   session and every sub-agent carries the new row.

`python3 scripts/data-model.py` fails when a family has no row, when one has two,
when a row names a folder the tree does not have, when a CORE wrapper row has no
`route:`, and when a generated block or `kernel/families.yaml` was edited by hand. In
the CORE repo it also fails when a `skill:` or `guide:` does not resolve, and it
holds `AGENTS.md` to the `kernel:` block of the yaml: the `@kernel/families.yaml`
import, only the declared `## ` sections, no family table, at most
`max_table_rows` table lines and `max_bytes` bytes (Codex reads 32 KiB of the file
and drops the rest silently). In a fork those last checks only warn, and an edited
`AGENTS.md` moves to `identity/agent/INSTANCE.md` with
`python3 scripts/migrate-entry-file.py --file AGENTS.md`. `--mutate` proves each
check can fail.
