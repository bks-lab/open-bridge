---
description: Read-only catalogue of every Bridge feature with "when you need it" + how to activate. Surfaced in Phase E of onboarding (no questions, just info) and as the body of /bridge-onboard --features. Source of truth for what Bridge can do without making the user feel quizzed.
type: reference
last_updated: 2026-10-28
---

# Feature Catalogue — What Bridge Can Do

Read-only. **Never asks** — only shows what's available and when it makes
sense to activate. Used in two contexts:

1. **Phase E of `/bridge-onboard`** — printed at the end of the wizard
   so the user sees the surface they didn't activate, with a clear
   re-entry path
2. **`/bridge-onboard --features`** — interactive walk through the same
   catalogue when the user wants to explore later
3. **The cockpit's Setup area** (Settings, Setup) lists the features that are off here, each
   with its **Activate:** step, read from [`features.yaml`](features.yaml),
   this catalogue as data (one entry per `### ` heading below, or a skip
   with its reason; `scripts/tests/test_bridge_cockpit_setup.py` holds the
   two equal, so a new heading needs its entry there)

## Display Principles

- **No surprise quiz.** Each entry is descriptive, not interrogative.
- **"When you need it" beats "what it is."** Sell the moment, not the
  spec.
- **Show positive evidence only.** If Phase B's scan saw something
  relevant, surface it ("found N accounts in Phase B"); if it saw
  something the user deferred, say so ("you said later — I'll remind in
  30 days"). If nothing matched, **omit the evidence line entirely** —
  never print "not detected" / "no signal".
- **One-line re-entry path.** Every entry ends with the exact command
  to activate.
- **Bridge will surface itself — but only truthfully.** Under `broader`, end with
  the trust-builder: "I'll notice when one of these becomes relevant and bring it up —
  you don't need to memorise this list." Under **confined** (the default), the evidence
  heuristics don't run, so DON'T claim you'll notice — say: "You drive this — nothing is
  scanned; `--features` to browse, `--add` to turn one on." (See the gated closer at the
  end of this file.)

## Grouping

By life-domain, not by config block. Each group carries the `focus` slug used by
`purpose.focus` (see § Purpose Banding):

| # | Group | `focus` slug |
|---|---|---|
| 1 | Identity & Filing | `identity` |
| 2 | Communication & Calendar | `communication` |
| 3 | Infrastructure | `infrastructure` |
| 4 | Productivity & Knowledge | `productivity` |
| 5 | Integrations | `integrations` |
| 6 | Visualisation & Polish | `visualization` |

Order within each group: highest-evidence-likelihood first, niche last.

## Purpose Banding

This is **the do-everything fix** — and it must work in confined mode too (the
catalogue is the confined user's only feature surface). It reads
`bridge-config.yaml.purpose`:

- **`purpose.statement` + `purpose.focus` set** → print `purpose.statement` as the
  catalogue header line, then split the six groups into two bands:
  - a lead band **"Most relevant to '{statement}'"** — the groups whose `focus`
    slug is in `purpose.focus`, in `focus` order;
  - a collapsed/dimmed secondary band **"Beyond your focus — here whenever you
    need it"** — the full remainder, every other group, in catalogue order.
- **Empty purpose** (`statement: ""` + `focus: []`) → today's flat grouped
  catalogue, byte-for-byte (all six groups in numeric order, no bands, no header).

**Hard rule — banding ORDERS, DIMS, and LABELS; it never removes, hides, or gates.**
Nothing is dropped: every group, every feature, and every one-line re-entry command
appears in both modes — the secondary band is collapsed/dimmed, not omitted. The
trust-closer is printed unchanged in both modes. `purpose.focus` is never an
allowlist; treating it as one is a bug.

---

## 1. Identity & Filing

### Personas
**What:** Multiple identities you hold — freelancer, private, GmbH director, landlord — each with its own tax numbers, signature blocks, and document-filing destinations.

**When you need it:** You write letters or invoices under different legal entities. You file tax bundles to a Steuerberater per persona. You want skills to know which letterhead to use.

**Scan evidence:** Personas are deliberately not detected from initial scan — the signal is too weak and the questions too intimate. Bridge will surface a suggestion later if it sees recurring traffic with a Steuerberater address or distinct mail signatures.

**Activate:** `/bridge-onboard --add personas`

### Document Sensor
**What:** Inbox-scanning that auto-routes PDFs and scans to PARA / Johnny Decimal / custom folders. Audit trail per file. Persona-aware queues for tax bundles.

**When you need it:** You drop scans into an inbox folder and want them in the right place without manual sorting. You file tax-relevant documents per legal entity.

**Scan evidence:** {if doc_sensor surfaced in Phase C → "you decided X"; else → omit this line}

**Activate:** `/bridge-onboard --add doc-system`

### Mail / Calendar Accounts
**What:** `identity/accounts/<id>.yaml` declares which mail and calendar accounts Bridge knows about. Secrets stay in KeyVault / 1Password (referenced by URI, never stored).

**When you need it:** You want skills like `/email-manager`, `/outlook-attachment-processor`, or Graph-based calendar pull to know which account to authenticate against.

**Activate:** `/bridge-onboard --add accounts`

---

## 2. Communication & Calendar

### Mandants
**What:** Recipient groups — team, family, friends, colleagues, individual. Each contains persons with channel preferences (iMessage primary, email fallback, etc.).

**When you need it:** You send the same kind of message to the same people repeatedly (weekly family photo, Monday team report, birthday reminders). Mandants give those addressees structure so calendar entries can target them.

**Activate:** `/bridge-onboard --add mandants`

### Calendar
**What:** `workflow/calendars/entries.yaml` holds every scheduled outbound action — what gets sent, to whom, when, how often. Duration-aware (effective_at = delivery_at − duration_estimate_min). Multi-recipient via mandants.

**When you need it:** You run recurring outbound communication — newsletters, status reports, birthday pings, weekly digests. Anything that wants "send this to that group every Friday."

**Activate:** `/bridge-onboard --add calendar` (typically pairs with mandants)

### Channels
**What:** Outbound transports — iMessage, email, Telegram, voice. Each declared in `infra/channels/<id>.yaml` and usually backed by a launchd/systemd unit on a remote.

**When you need it:** You want Bridge to actually send things (not just draft them) through a specific transport. Most users wire one channel per outbound use-case.

**Activate:** `/bridge-onboard --add channels`

### Voice Messages
**What:** Personal voice-clone for audio messages — Bridge can speak arbitrary text in your voice and deliver via iMessage / email.

**When you need it:** You send voice messages to family or clients and want them to sound like you, not like a generic TTS bot. Requires a separately prepared voice clone (Chatterbox Multilingual or similar).

**Not shipped:** open-bridge does not include a voice skill — treat this
entry as a private/org-overlay skill idea. Voice cloning involves audio
samples and model setup; see `docs/extension-model.md` for adding private
skills.

---

## 3. Infrastructure

### Remotes
**What:** `infra/remotes/<id>.yaml` per physical/virtual machine you administer. SSH config, mesh-VPN (e.g. Tailscale) / LAN topology, Wake-on-LAN settings, service inventory, hardware notes.

**When you need it:** You say "wake alice-mini", "is alice-nas online", "ssh into the workshop PC". You want fleet ops (status across all boxes) and Wake-on-LAN to just work.

**Scan evidence:** {if a mesh-VPN surfaced in Phase C → "you decided X"; else if known_hosts hit → "I saw N hosts in ~/.ssh/known_hosts"; else → omit this line}

**Also:** a machine that is always on can become the arm of your Bridge, watching while you are away and filing what needs you into the inbox. Guide: `docs/always-on-machine.md`.

**Activate:** `/bridge-onboard --add remotes`

### Scheduled Jobs
**What:** Recurring jobs as native `launchd` (macOS) / `systemd` timers / `cron` units — a morning briefing, a nightly sync, a weekly digest — declared in `workflow/workloads/` and installed on a machine by `/workload`. CORE skill (`skills/workload`).

**When you need it:** You have a machine (see *Remotes*) and want something to run on a timer without you being there. Pairs with *Channels* for timed outbound.

**Scan evidence:** {if a machine was offered/scanned → "the {name} you mentioned can run these"; else → omit}

**Activate:** `/bridge-onboard --add schedule`

### Backups
**What:** A declarative topology of sources × targets × pipelines. **In open-bridge CORE this is the data-model + template only** (`infra/backups/`) — a version-controlled description of what should be backed up. The `/backup` **executor** (drift detection, running rclone/restic/rsync) is a **separately-installed skill** — "CORE ships the data model, not an executor". Time Machine is documented, never triggered.

**When you need it:** You run multiple backup destinations (NAS + external + cloud) and want a single source-of-truth. A dedicated machine can be a backup target. Especially valuable if you've already lost something once.

**Activate:** `/bridge-onboard --add backups` (scaffolds the topology; install the executor skill separately to run it).

### M365 / Exchange Admin (example of an org-overlay skill)
**What:** Shared-mailbox provisioning, delegate permissions, Exchange Online cmdlets via `pwsh`. Specifically for admins of a Microsoft 365 tenant. Not shipped with open-bridge — this is an example of a skill an org overlay can bring along.

**When you need it:** You administer a small-to-medium M365 tenant and provision Shared Mailboxes / Owner mailboxes for cloud services. Not relevant for end-users.

**Activate:** Build it in your org overlay (or seed repo) as `skills/m365-admin/`; it then autoloads on relevant triggers, no config flip needed.

---

## 4. Productivity & Knowledge

### Task Management
**What:** `work/log.md` (Claude's working memory across sessions) + `work/board.md` (generated task surface) + `work/tasks/<slug>/` (finite multi-day work with STATUS.md) + `work/streams/<slug>/` (long-runners). Standing orders fire only when this is on.

**When you need it:** You want Claude to remember what you did yesterday. This is the single biggest difference between a useful assistant and an amnesiac chatbot.

**Default:** Strongly recommended `on` in Phase D. Skip only if you specifically want a stateless chat.

**Activate:** Already covered in Phase D; toggle via `bridge-config.yaml.work.enabled`.

### Knowledge / Wiki Repo
**What:** Separate Git repo for documentation (your wiki / knowledge base), wired to Bridge via `/knowledge-repo-init`. Cross-link from task STATUS.md to wiki pages; `/debrief` Phase 6 routes protocols into the wiki.

**When you need it:** Your documentation is outgrowing the Bridge repo (or you want it shareable separately). You want a stable wiki layout (areas, frontmatter conventions, MOC patterns).

**Activate:** Run `/knowledge-repo-init` directly — it's its own wizard.

### Meeting Transcription & Debrief
**What:** `/debrief` (transcript → 7-category insights + protocol generation + task proposals), shipped with open-bridge. Automated transcription is optional and bring-your-own — either your own tool dropping a transcript into imports (no config needed), or the shipped reference pipeline, `skills/meeting-transcription/` (whisper.cpp + pyannote diarization on a worker host or a single local machine), which now ships as CORE.

**When you need it:** You record meetings (own or others) and want them processed into structured notes instead of buried as audio files. The reference pipeline is worth it once transcription volume justifies provisioning a worker; for occasional use, any manual transcription tool + drop-in-imports is simpler.

**Activate:** `/debrief` autoloads on triggers with no setup. For automated transcription, add the `integrations.transcription` block to `bridge-config.yaml` per [`docs/transcription-worker.md`](../../../docs/transcription-worker.md) (no interactive `--add` wizard — it's a provisioning step, not a toggle) and follow the reference pipeline's `references/deployment.md`, or point `sync_script` at your own worker.

### Banking / Finance
**What:** Read-only finance integration — account balances, transaction lookups, "is invoice X paid?". Never triggers transfers automatically. MoneyMoney is the reference implementation (read via AppleScript, ships a `/moneymoney` skill); other finance apps map to the same capability.

**When you need it:** You manage bank accounts via a finance app and want invoice-paid checks during freelancer workflows.

**Scan evidence:** {if a finance app detected → "found N accounts in Phase B"; else → omit this line}

**Activate:** Skill autoloads on trigger; no config flip needed.

### Sub-Agents (Claude Code only)
**What:** Named isolation workers declared in `.claude/agents/<name>.md`. Each takes a heavy, parallel, or noisy task and returns only a structured summary, so raw output (log dumps, file trees, API results) never fills your main session. open-bridge ships `archivist` (document intake); everything else routes through the built-in `general-purpose` agent until you add your own.

**Non-Claude note:** sub-agents are a Claude Code primitive — other tools (Copilot CLI, Gemini, Codex, Cursor) have no isolation-worker API, so skills dispatch the same logic inline instead. No capability is lost; only the in-session context isolation differs. The `.claude/agents/*.md` files still document each pattern for any Claude Code session.

**When you need it:** A task keeps flooding your context (incident log triage, multi-file analysis, batch web fetches), or you want several independent jobs to run in parallel without interleaving their output.

**Activate:** Drop a `.claude/agents/<name>.md` with frontmatter (`name`, `description`, `tools`, `model`) — auto-discovered at session start, no registration. Dispatch via the `Task` tool with `subagent_type: <name>`.

### Bridge-Agent (persistent, addressable A2A endpoint)
**What:** The *outward* counterpart to sub-agents. A persistent, addressable agent that fronts a persona over the **A2A protocol** — a long-running endpoint people (or peer bridges) can reach to ask about you or hand you a request. The CORE scaffold ships in `agents/` (`agents/_runtime`, `agents/_template`, `a2a-sdk` dependency); see `docs/representative-agent.md`. This is the single richest thing a **dedicated machine** can host (see *Remotes* / *Scheduled Jobs* / *Channels* — it wants a box that's always on).

**Not to be confused with:** sub-agents (ephemeral, inward, in-session isolation workers — the opposite shape), and with any *multi-agent agent framework* — those live in downstream org/personal ecosystems and are **not** open-bridge CORE. What CORE ships is the **single-agent** A2A primitive.

**When you need it:** You want an always-on agent that others can message / that keeps running and represents you, rather than a worker that runs once and returns a summary.

**Activate:** Start from `agents/_template` per `docs/representative-agent.md`; host it on a machine you offered (`--add remotes` for the box, `--add channels`/`--add schedule` for its transports and timers).

---

## 5. Integrations

### GitHub Projects
**What:** Issue boards + custom fields (single-select, text, number, date) read/written through `github-projects-manager` skill. Per-project YAML config in `workflow/projects/<slug>.yaml`.

**When you need it:** You actually use GitHub Projects V2 boards for task tracking (not just issues). Multiple projects with structured field schemas.

**Activate:** `/bridge-onboard --add github-projects`

### Azure DevOps Boards
**What:** Same shape as GitHub Projects but for ADO. Read-only currently; write-paths land per use-case.

**When you need it:** You work in an org that uses ADO Boards.

**Activate:** `integrations.ado.enabled: true` in `bridge-config.yaml`.

### Context Sources (Teams / Outlook)
**What:** Inbound providers that feed `/briefing` and `/debrief` with calendar, chat, and meeting signals. Capability-decoupled: providers declare what they `provide:`, skills discover by capability.

**When you need it:** You want your daily briefing to know about today's meetings, recent Teams chats, or Outlook calendar entries — without manually pasting them.

**Activate:** Edit `integrations.context_sources.*` in `bridge-config.yaml` and wire the matching skill (e.g. `teams-reader`).

### Multi-Upstream Promote
**What:** Multi-repo promotion routing — `scope: core` commits route to OSS upstream, `scope: org` to your org overlay upstream, `scope: user` stays local. `/bridge-promote` is the surface.

**When you need it:** You're contributing to an OSS Bridge variant (open-bridge), an internal Bridge variant, or both. Most users start with `upstreams: []` and wire when the destination repos exist.

**Activate:** `/bridge-onboard --upstream`

---

## 6. Visualisation & Polish

### Bridge-Deck (pixel-art visualiser) — not yet public, coming soon
**What:** Optional Apache-2.0 daemon (separate repo `bks-lab/bridge-deck`, still private — do not suggest until it ships) that polls Bridge state read-only and renders agents as walking sprites + calendar timeline + mandant directory.

**When you need it:** You run multiple agents and want a live "office view" — not for the work, for the joy. Or you do demos.

**Activate:** Install on a chosen remote per `docs/bridge-deck.md` — its collectors poll your Bridge files directly, nothing else to wire.

### Bridge Cockpit (watch and steer, early version)
**What:** A local web page (127.0.0.1 only) that watches and steers the whole Bridge: the briefing, your work (inbox and tasks), agent tabs and sessions, workers, machines and token use, with buttons that act. Operational, not pixel-art. An early version (alpha) that is still being extended: say so when offering it.

**When you need it:** You want everything at a glance in a browser tab and to act from there, not via CLI commands.

**Activate:** asked in the wizard (Phase D, D1e) whenever task management is on; otherwise `python3 scripts/bridge-cockpit.py enable` (`cockpit.enabled: true` in `bridge-config.yaml`) or `/bridge-onboard --add cockpit`, then `/cockpit`. The first visit opens with a short tour of the page (skippable, `cockpit.tour: false` switches the offer off), and "Explain this page" lays notes over any page. While something still keeps the cockpit from working well (task management off, no terminal driver, no inbox runner, only the built-in or a template-copied briefing profile, GitHub on without a signed-in `gh`), the welcome offers its **Setup** area of Settings first; that area also lists the features of this catalogue that are off, each with its Activate: step, and runs that step only in the agent tab "Let AI do it" opens (`cockpit.setup: false` leaves it out). Guide: `docs/bridge-cockpit.md`.

### Cockpit at login (macOS)
**What:** A login item for this Bridge's cockpit: macOS starts it at login and again after a crash, never after `stop`. The Setup page reads whether the item is there, not a config value.

**When you need it:** The cockpit should simply be there, without `/cockpit` after every restart.

**Activate:** `python3 scripts/bridge-cockpit.py autostart on` (off: `autostart off`, state: `autostart status`). It keeps the PATH of the shell that switched it on. Guide: `docs/bridge-cockpit.md`, Always there.

**Offer only when** the cockpit is on and the computer is a Mac.

### Cockpit relay (Claude Code mod, early access)
**What:** Lets the cockpit hand a question to the Claude Code session that steers the others ("To the control session" on the page). It only heartbeats and submits signed questions; no card, no command. Claude Code only (function hooks).

**When you need it:** You use the cockpit and want questions that need the day's context, or should act at once, to reach your control session.

**Activate:** From the Bridge folder `claude plugin marketplace add ./mods --scope local` and `claude plugin install cockpit-relay@open-bridge-mods --scope local`, with `cockpit.enabled: true`. Guide: `docs/bridge-cockpit.md` section 5, `mods/cockpit-relay/README.md`.

**Offer only when** the session runs in Claude Code, the cockpit is on, and `mods/cockpit-relay/` exists in this Bridge.

### Jev in the cockpit (optional integration)
**What:** Typed judgments from Jev (api.typesafe.ai) on the cockpit: urgency, impact, effort and "only you" per task, a suggested first task, and a work page ordered by Jev on request. Only titles, short summaries, labels and priorities leave the machine; a page can keep sections or words private (`jev:` on the profile page).

**When you need it:** You have a Jev (TypeSafe) API key and want a second opinion on what to do first.

**Activate:** Put the key in the keychain, then `integrations.typesafe.enabled: true` and `key_ref: keychain://<service>/<account>` in `bridge-config.yaml`. To switch it off again, `enabled: false`: the tab, the strip and every call disappear. Guide: `docs/bridge-cockpit.md` (Jev).

**Offer only when** the cockpit is on and the person says they have a Jev or TypeSafe key. Without a key, never mention it: it is off and costs nothing.

### Themes
**What:** YAML files in `themes/` control user-facing vocabulary only — never tools, delegation, or goals. Switch via `theme:` in `bridge-config.yaml`.

**When you need it:** You want German role names (`professional-de`). Or you build a custom theme.

**Activate:** Already chosen in Phase D; edit `bridge-config.yaml.theme` to change later.

---

## Trust-Building Closer

End the catalogue (both in Phase E and `--features`) with the closer — **gated on
`discovery.mode`**, because the weekly evidence heuristic only runs under `broader`.

**Broader:**

```
You don't need to memorise this. Bridge surfaces relevant features
proactively:

  • Every Wednesday in /briefing, I check whether new evidence has
    appeared and propose ONE feature at most. You can defer or decline.
  • Any time you ask me to do something I don't have configured, I'll
    explain how to activate it.
  • /bridge-onboard --features lets you walk this catalogue interactively.
  • /bridge-onboard --add <feature> activates a single feature with
    setup help.

Nothing is locked in. Everything is opt-out via bridge-config.yaml.
```

**Confined (default) — do NOT promise the weekly evidence check; the heuristic never
runs under confined. Say what actually happens:**

```
You don't need to memorise this. You drive activation — nothing is scanned:

  • /bridge-onboard --features walks this catalogue interactively.
  • /bridge-onboard --add <feature> turns a single feature on, with setup help.
  • Ask me to do something I don't have configured, and I'll explain how to enable it.
  • I still resurface anything you deferred. Want evidence-based suggestions?
    /bridge-onboard --rescan broadens (per-item permission, always).

Nothing is locked in. Everything is opt-out via bridge-config.yaml.
```

This is the philosophical closer: Bridge is on your side, not nagging — and it tells the
truth about what confined mode does and doesn't do.

**Offer-derived carve-out (confined-safe).** Confined turns off *scanning*, not *listening*.
If the user NAMED a resource in their purpose or free-text — a machine, a device — the
resource-offer advisory (`workflow.md` Phase A step 10) still fires under confined, because
it is derived from their words, not a scan. In that case, do not open with bare "nothing is
scanned"; lead with what the named resource can host:

```
You named a machine — here's what it can host (CORE, all opt-in):
  • fleet ops · /bridge-onboard --add remotes
  • always-on bots/channels · /bridge-onboard --add channels
  • scheduled jobs · /bridge-onboard --add schedule
  • a persistent, addressable Bridge-Agent (A2A) · see agents/ + docs/representative-agent.md
```

## State Coupling

This catalogue reads `work/onboarding-state.yaml` if it exists, and
annotates each entry accordingly:

| State | Display annotation |
|---|---|
| `accepted` | ✓ enabled |
| `deferred (remind_after: <date>)` | ⏸ deferred until {date} |
| `silenced` | hidden (don't surface) |
| `nothing_found` | (no signal yet) |
| `not_evaluated` | (not yet considered) |
| (no state) | catalog gained this since your onboarding — `--add <name>` to try it |

The `--features` mode lets the user click into any entry and re-decide;
that re-decision updates `onboarding-state.yaml` and (if accepted) runs
the matching S-block from `smart-suggestions.md`.
