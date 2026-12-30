---
summary: "A question-to-location map: the question in the words somebody asks it on the left, the file that answers it on the right. CORE ships the CORE rows; an instance appends its own in work/where-things-live.md"
type: reference
last_updated: 2026-11-29
related:
  - ../rules/knowledge-growth.md
  - structure.md
  - ../scripts/check-where-things-live.py
---

# Where things live

You have a question right now and do not know which file answers it. Find the
question below; the right column is the file, with a section where the file is
long. Two other documents sound similar and answer something else:
[`rules/knowledge-growth.md`](../rules/knowledge-growth.md) says where **new**
knowledge should go, and [`docs/structure.md`](structure.md) says how the tree is
**laid out**. Neither helps when you already have the question.

The answer usually exists already, often in a reference file of a skill nobody
thought to open. Searching finds it only when you already know the words it was
written in, which is why this map is written in the words of the question instead.

**Your question is not here?** Answer it, then propose the row: the question the
way you would have asked it, the file that answered it. A CORE answer goes into
this file, an answer that lives in this instance goes into the instance file
(§ Adding rows). Answering and leaving the map as it was means the next person
searches again.

## Configuration

| Question | Where |
|---|---|
| Which config family answers this, and when do I read its folder? | [`kernel/families.yaml`](../kernel/families.yaml), generated from [`docs/data-model.yaml`](data-model.yaml) |
| Which fields does a new config file of a given type take? | [`rules/file-creation.md`](../rules/file-creation.md#where-templates-live-lookup-table), then that type's `_template.yaml` and `_schema.yaml` |
| Which folder does a new kind of config go in? | [`docs/structure.md`](structure.md#cluster-wrappers--default-to-folder) |
| Which AI CLI handles each service, and how can a worker choose one? | [`docs/ai-services.md`](ai-services.md), `workflow/ai-services/` |
| Does this file ship to open-bridge, or stay in my instance? | [`docs/structure.md`](structure.md#core--user-split), [`docs/extension-model.md`](extension-model.md) |
| Where does a document about my own instance go? | `docs/user/` ([`rules/knowledge-growth.md`](../rules/knowledge-growth.md#the-tiers)); a fork that kept one in `docs/` moves it with [`scripts/migrate-docs-tier.py`](updating.md#once-docs-is-tiered-by-folder) |
| What does every session read before its first answer, where does each piece live, and which file links it? | [`docs/kernel.md`](kernel.md), [`kernel/manifest.yaml`](../kernel/manifest.yaml) |
| How does a skill find every file of one config type? | [`rules/discovery.md`](../rules/discovery.md#contract) |
| Which field values and states may I set on a tracker board? | [`workflow/projects/_template.yaml`](../workflow/projects/_template.yaml), then the instance's `workflow/projects/<slug>.yaml` |
| Where does a secret go, and how does a config file refer to it? | [`rules/secret-placement.md`](../rules/secret-placement.md), [`infra/secret-stores/_template.yaml`](../infra/secret-stores/_template.yaml) |
| Which cloud tenant and subscription does a command need? | [`docs/cloud-accounts.md`](cloud-accounts.md) |
| Which design (colours, fonts, brand) does this piece of work use, and where does another brand go? | [`DESIGN.md`](../DESIGN.md#designs-in-this-bridge), then `python3 scripts/designs.py resolve`; brands live in `identity/designs/` |
| Which machine is "my PC", and how do I reach it? | [`skills/remote/references/fleet.md`](../skills/remote/references/fleet.md#stage-1--identify-target), then the instance's `infra/remotes/` |
| Where is another Bridge the user names, and how do I reach it? | [`docs/multi-instance.md`](multi-instance.md#instance-registry), then the instance's `infra/instances/` |

## Gates: how an operation is guarded

| Question | Where |
|---|---|
| What does a session check before it answers the first message? | [`AGENTS.md`](../AGENTS.md#session-start-detection-automatic); special states: [`rules/session-start.md`](../rules/session-start.md) |
| Do I have to ask before I start changing things? | [`AGENTS.md`](../AGENTS.md#consult-before-write), [`rules/task-management-workflow.md`](../rules/task-management-workflow.md#intent-classification) |
| How do I hand over a goal that is bigger than one change, and what may the Bridge then do alone? | [`skills/delegate/SKILL.md`](../skills/delegate/SKILL.md#2-what-the-coordinator-may-do) |
| How do I tackle a goal of any kind with several agents, or several projects at once? | [`skills/tower/SKILL.md`](../skills/tower/SKILL.md) |
| Which working rules does a repository have before I write to it (issues, PRs, labels, commits)? | [`rules/operations.md`](../rules/operations.md#context-switching), then `python3 scripts/repo-rules.py <path or owner/repo>` |
| What is a repository missing before an agent can work in it alone? | [`skills/repo-readiness/SKILL.md`](../skills/repo-readiness/SKILL.md#1-scan), `python3 scripts/repo-rules.py --readiness <path or owner/repo>` |
| What must I read before I create a new file? | [`rules/file-creation.md`](../rules/file-creation.md#pre-write-checklist) |
| May I push this branch to that remote? | [`rules/push-guard.md`](../rules/push-guard.md#the-invariant) |
| What is scanned before a file moves to open-bridge? | [`rules/promote-safety.md`](../rules/promote-safety.md#what-to-scan) |
| What do I owe after a push before I call it done? | [`rules/ci-discipline.md`](../rules/ci-discipline.md) |
| How do I run every check CI runs on my own machine? | [`docs/updating.md`](updating.md#check-everything-after-a-merge) |
| When does work need an independent review before "done"? | [`rules/operations.md`](../rules/operations.md#pre-done-independent-review) |
| How do I have an important message checked from several sides before it goes out? | [`rules/multi-agent-review.md`](../rules/multi-agent-review.md) |
| May I trust a `status:` field that says a service is running? | [`rules/deploy-reconciliation.md`](../rules/deploy-reconciliation.md#the-rule) |
| How much may a session load before it starts working? | [`context-budget.yaml`](../context-budget.yaml) |
| How does a CORE change get from my instance to open-bridge? | [`rules/operations.md`](../rules/operations.md#coreuser-separation), [`rules/core-fix-workflow.md`](../rules/core-fix-workflow.md) |
| What happens before an overlay writes into my tree? | [`rules/org-overlays.md`](../rules/org-overlays.md) |

## Skills: what they do and what they may write

| Question | Where |
|---|---|
| What may a skill change about itself, or about the Bridge, without asking? | [`rules/learning-autonomy.md`](../rules/learning-autonomy.md#the-four-layers) |
| May a CORE skill hard-code an ID, a name or a query? | [`docs/extension-model.md`](extension-model.md#generic-core-skills--the-one-never-hardcode-principle) |
| Which tier does a skill ship to, and who decides? | [`AGENTS.md`](../AGENTS.md#skills-universal) |
| Which skill must a given keyword trigger? | [`rules/skill-routing.md`](../rules/skill-routing.md) |
| Should this skill step be written as a procedure or marked as a workaround? | [`rules/file-creation.md`](../rules/file-creation.md#writing-skill-steps-procedure-or-workaround) |
| Where does a lesson about one skill go? | [`docs/skill-learnings.md`](skill-learnings.md) |
| Where does a file a task produces go? | [`rules/task-management-workflow.md`](../rules/task-management-workflow.md#deliverables-location--never-tmp) |

## External tools and their conventions

| Question | Where |
|---|---|
| How are GitHub issues read and normalised for the briefing? | [`trackers/github.md`](../trackers/github.md) |
| How are Azure DevOps work items read and normalised for the briefing? | [`trackers/ado.md`](../trackers/ado.md) |
| How are GitLab issues read and normalised for the briefing? | [`trackers/gitlab.md`](../trackers/gitlab.md) |
| Which GraphQL call does a GitHub Projects operation need? | [`skills/github-projects-manager/references/graphql-patterns.md`](../skills/github-projects-manager/references/graphql-patterns.md) |
| What is a tool called in the agent client I am running in? | [`docs/tool-mapping.md`](tool-mapping.md) |
| Which colour, font or spacing does a page or slide use? | [`DESIGN.md`](../DESIGN.md) |
| Which slash commands exist? | [`docs/commands.md`](commands.md) |

## Decisions: where they were recorded, and why

| Question | Where |
|---|---|
| Why was a learning proposal accepted, rejected or deferred? | [`work/_learning/audit-trail.md`](../work/_learning/audit-trail.md), empty in CORE and filled by the instance's own reviews |
| Why was a context-budget cap raised? | [`context-budget.yaml`](../context-budget.yaml), the `note:` of that item |
| Why does the push guard block a user branch? | [`rules/push-guard.md`](../rules/push-guard.md#why-this-rule-exists) |
| Where was yesterday's work and its reasoning written down? | [`docs/work-system.md`](work-system.md#log-format--one-file-per-period-daily-blocks), the instance's `work/log.md` |
| What changed in a release? | [`docs/changelog.html`](changelog.html) |

## Knowledge and work

| Question | Where |
|---|---|
| Where does a new piece of knowledge belong? | [`rules/knowledge-growth.md`](../rules/knowledge-growth.md) |
| How do I correct or update a document, and where does the change go? | [`rules/knowledge-growth.md`](../rules/knowledge-growth.md#the-tiers) for the tier, [`rules/operations.md`](../rules/operations.md#coreuser-separation) for the upstream it reaches, [`rules/language-policy.md`](../rules/language-policy.md) for the language |
| What goes into the memory base, and where is it on disk? | [`docs/memory.md`](memory.md) |
| Where does a task live, and what does its status mean? | [`docs/work-system.md`](work-system.md#status-semantics) |
| What still needs me, and how does an open item get closed? | [`docs/inbox.md`](inbox.md) |
| How does a session that starts in another repo get my Bridge (manual, log, inbox, skills, memory)? | [`docs/bridge-attach.md`](bridge-attach.md) |
| How does a held answer or another urgent inbox item reach my phone, and how do I approve it there? | [`skills/inbox-notify/SKILL.md`](../skills/inbox-notify/SKILL.md) |
| What does my briefing show, from which trackers, and how do I change it? | [`docs/briefings.md`](briefings.md) |
| What comes into the daily block, and how do I add a source of my own? | [`docs/briefings.md` § The daily block](briefings.md#the-daily-block) |
| How do I choose the cockpit's tabs, columns, marks and language? | [`docs/bridge-cockpit.md`](bridge-cockpit.md) § 8 |
| Which language does my Bridge answer in, and what does `language.conversation: auto` mean? | [`rules/language-policy.md`](../rules/language-policy.md#axis-b-values) |
| How do I see and steer the whole Bridge in a browser (inbox, tasks, agent tabs, machines)? | [`docs/bridge-cockpit.md`](bridge-cockpit.md) (early version) |
| What still keeps my cockpit from working well, and which features can I still switch on? | the cockpit's Settings, Setup: [`docs/bridge-cockpit.md`](bridge-cockpit.md) "The Setup page" (`scripts/bridge-setup.py`) |
| What is in `mods/`, and how do I install or test a mod? | [`mods/README.md`](../mods/README.md) |
| How do the day's agent tabs get planned and steered, with or without a terminal tool? | [`docs/workplace.md`](workplace.md) |
| Which session may build or merge in a repository now, and how long do I wait for it? | [`docs/slots.md`](slots.md) (`scripts/slot.py`) |
| How does a machine that is always on become the arm of my Bridge? | [`docs/always-on-machine.md`](always-on-machine.md) |
| How do I close a task? | [`docs/work-system.md`](work-system.md#3-step-close) |
| Which task, open or closed, mentioned a word, and in which file? | [`docs/work-system.md`](work-system.md#finding-work) (`scripts/work-find.py`), in the cockpit the search of [the files view](cockpit-files.md) |
| Which view does the cockpit's work tab open on, and how do I switch it? | [`docs/cockpit-files.md`](cockpit-files.md) (`cockpit.work_view`, `cockpit.focus_to_files`, `cockpit.files_scope`) |
| Why does the cockpit call a row Bot, Session, Skill or Other source, and how do I name my own sources? | [`docs/bridge-cockpit.md`](bridge-cockpit.md) "Where a row comes from" (`cockpit.origin_map`) |
| What does a row of the work log look like? | [`AGENTS.md`](../AGENTS.md#logging), [`docs/work-system.md`](work-system.md#log-format--one-file-per-period-daily-blocks) |
| Which always-on orders apply to every session? | [`protocols/standing-orders/README.md`](../protocols/standing-orders/README.md) |
| Which language must a file be written in? | [`rules/language-policy.md`](../rules/language-policy.md) |
| How do I read one project's entry without loading the whole registry? | [`docs/context-index.md`](context-index.md#using-it) |

## Adding rows

**CORE rows** live in this file and ship with open-bridge. **Instance rows** live
in `work/where-things-live.md`, a file CORE never ships: the answers to an
instance's own questions sit in its own skills, config and external stores, and
none of that may travel upstream. `work/` is instance content as a whole folder,
so every router already keeps the file home (promote, sync, contribute, the
push guard), and because upstream never writes it, an upstream merge never
touches an instance's rows. Create it the first time you need it, with the same
two-column table; links are relative to `work/`:

```markdown
# Where things live: this instance

| Question | Where |
|---|---|
| Which wiki holds the customer runbooks? | [runbooks](https://wiki.example.org/runbooks) |
| Which field values does our main board take? | [`workflow/projects/main.yaml`](../workflow/projects/main.yaml) |
```

Three rules for every row, in either file:

1. **The left column is a question**, opening the way a question does (how, what,
   where, which, may, does, ...) and ending in `?`, in the words somebody who is
   stuck would use. "How do I write a comment that renders on the tracker?", not
   "Tracker conventions". A reader should recognise their own question, not deduce
   it. This is the property that decays first.
2. **The right column is a link** that resolves, with a `#section` where the file
   is long. An external store is a link too.
3. **An instance row adds a question**; it does not repeat a CORE one. When the
   instance answers a CORE question differently, that is a fork of the answer and
   belongs in the file the CORE row points at.

`python3 scripts/check-where-things-live.py` holds both files to these rules: a
row that is not a question, a link that does not resolve (or resolves only on a
case-insensitive disk, or outside the repository), an anchor the target does not
have, and a question asked twice. CI and `bridge-audit` Check 15 both run it, on
the CORE file and, where it exists, the instance file. The question test is
mechanical: it catches "Tracker conventions" and "Tracker conventions?", not a
question nobody would actually ask, so a reviewer still reads the left column.

Rows are written by people who got stuck, not generated from the tree. A
generated table of contents is the thing this map deliberately is not.
