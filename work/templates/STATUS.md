# yaml-language-server: $schema=./_schema.status.yaml
---
# Copy this file to work/tasks/<slug>/STATUS.md when starting a new task
# (or work/streams/<slug>/STATUS.md for a long-runner — KIND = the folder).
# Validate with:
#   check-jsonschema --schemafile work/templates/_schema.status.yaml \
#                    work/tasks/<slug>/STATUS.md
#
# Three-axis routing (see AGENTS.md § Task Sync Routing):
#   context: → workflow/contexts/<slug>.yaml   (WHERE we document)
#   mandant: → identity/mandants/<slug>.yaml   (WHO we address)
#   sync.github.project → workflow/projects/<slug>.yaml (WHICH board)

slug: <slug>                # = the task folder name (lowercase-kebab, ^[a-z][a-z0-9-]*$).
                            # Onboarding replaces <slug> so it matches work/tasks/<slug>/.
type: admin                 # Valid: refactor | incident | customer-comm | research |
                            # bug | feature | admin | talk | ops | infra | meeting.
                            # 'admin' is a sensible default for an onboarding first task.
status: doing               # backlog | doing | review | done — a fresh active task is 'doing'.
priority: P2                # P0 | P1 | P2 | P3
created: YYYY-MM-DD         # Real date — fill via `date +%Y-%m-%d`; NEVER leave YYYY-MM-DD.
last_updated: YYYY-MM-DD    # Same — `date +%Y-%m-%d`; equals `created` for a fresh task.

# Where this task came from, one line, as written by whoever started it: an inbox item, a
# meeting, a mail, a person ("inbox 20261020-1332 (claude): ...", "weekly sync 17.08").
# The cockpit names its source from it. Never blank; onboarding fills it.
origin: "<where this task came from>"

# Optional: the brief, what a card shows about this task. One shape with the `describe` event of
# an inbox item (_schema.status.yaml $defs/Brief, card_fields.py validate_brief). name (what the
# cockpit calls it where the H1 is a slug or long) at most 60 characters, stand (where it stands, one
# sentence) at most 140, goal at most 140 characters, story parts at most 80, at most 5 acceptance criteria of 120 (testable outcomes,
# not steps; a stream has none), no dash as punctuation. by is the model id as modelUsage reports
# it, never an alias; basis the sha256 prefix of this file without the block; edited turns true
# once a person changed it.
# brief:
#   name: "Invoices without a resend"
#   stand: "The format is agreed; the test run with the customer is next."
#   goal: "Invoices reach the customer without a manual resend"
#   story: {as: "an accountant", want: "every invoice delivered once", so_that: "nobody chases a resend"}
#   acceptance:
#     - "A rejected invoice shows up in the inbox within an hour"
#     - "No invoice is delivered twice"
#   by: claude-haiku-4-5-20251001
#   at: YYYY-MM-DD
#   basis: 0123456789abcdef
#   edited: false

# Optional — blocked is a FLAG, not a status: a blocked task stays doing/review
# and carries the reason here (presence = blocked).
# blocked_by: "<reason — presence means blocked; status stays doing/review>"
# blocked_since: YYYY-MM-DD        # the briefing counts "waiting N days" from here
# Optional: the next step and who takes it (bridge | me | a person). The briefing's
# triage view sorts the task by it; without one it lands under housekeeping.
# next: {what: "<next step>", who: me, due: YYYY-MM-DD, estimate_min: 30}
# With someone else and a check-in day (the cockpit's In progress, task.py next --who --check): until
# that day the task runs elsewhere, on it the cockpit asks how it stands.
# next: {what: "<next step>", who: "<a person>", check: YYYY-MM-DD}
# Optional: the model (haiku | sonnet | opus) and effort (low | medium | high | xhigh) an agent tab for this
# task starts with from the cockpit; set by hand, it beats Auto (docs/bridge-cockpit.md, cockpit.launch_model).
# model: opus
# effort: high

# Optional — set ONLY together with status: done. 'declined' = closed without
# completion (replaces a 'cancelled' status).
# outcome: declined

# Optional — link to routing defaults (resolves through workflow/contexts/)
# context: my-context

# Optional — link to recipients (resolves through identity/mandants/)
# mandant: my-mandant

# ---------------------------------------------------------------------------
# Sync block — explicit external bindings, overrides context defaults.
#
# Decision tree for every new task:
#   1. Is this purely local work?           → sync: { bridge_only: true }
#   2. Customer/team work tracked in GitHub? → fill sync.github (+ wiki)
#   3. Work tracked in Azure DevOps?        → fill sync.ado
#   4. Work tracked in Jira, GitLab, Linear? → fill sync.jira, sync.gitlab or sync.linear
#
# `bridge_only: true` is a legitimate answer, not a placeholder. State it
# explicitly so future-you knows this task was DELIBERATELY local.
# ---------------------------------------------------------------------------
sync:
  bridge_only: true         # Local-only default — correct for an onboarding first task
                            # (no GitHub/ADO dependency). Set false only when a block below is filled.

  # github:
  #   repo: my-org/my-repo
  #   issues: [42]                              # tracking issues, multiple allowed
  #   project: { org: my-org, number: 1 }       # GitHub Project V2 board

  # wiki:
  #   path: wiki/customers/example/projects/this-task/
  #   moc_update: wiki/customers/example/_MOC.md

  # ado:
  #   project: null
  #   work_items: []

  # jira:
  #   issues: [ACME-123]                        # issue keys
  # gitlab:
  #   issues: ["example-org/app#12"]            # group/project#iid
  # linear:
  #   issues: [ENG-42]                          # identifiers

# Optional — free-form references (kept for human readers)
# related:
#   - ../../log.md
#   - ../../board.md
---

# <Task Title>

## Situation

(What is this task about? What problem are we solving?)

## Status

(Current state, what's been done, what's blocked.)

## Next Steps

- [ ] First action
- [ ] Second action

## Stakeholder / Stakeholders

(Optional — who's involved beyond `mandant:` recipients.)

## Postmortem

(Set at task close. Optional — the task-close-postmortem skill prompts six
questions, all skip-able. Fill what's useful, ignore what's not. Frontmatter
fields `time_invested`, `estimate_vs_actual`, `lessons`, `bridge_gaps` are
the machine-readable counterparts; the prose below is for the human reader.)

### What went well

(1-N bullets, or skip)

### What went wrong / time burned

(1-N bullets, or skip)

### Where did the Bridge help / fall short

(skill / standing-order / rule / doc — or "nothing noteworthy")

### Concrete Bridge improvements proposed

(Each bullet here becomes a candidate Proposal under work/_learning/proposals/.
Filled by the postmortem skill — User just says yes/no per candidate.)
