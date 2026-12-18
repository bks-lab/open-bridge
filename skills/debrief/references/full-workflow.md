# Debrief — Full 7-phase workflow

The complete checkpoint-based processing pipeline for a meeting transcript.
Each phase completes before the next starts, with user confirmation at the
critical gates.

## Phase 1: Find Transcripts

**Phase 0 — Transcription pickup (config-gated, runs first):** if
`bridge-config.yaml` → `integrations.transcription.enabled: true`, fetch
finished transcripts from the pipeline worker **before** scanning, so they're
present for the Find below. `enabled: false` skips this silently. When the
whole `integrations.transcription` block is **absent** (not `false` — just
never configured), this is not a deliberate no, so before staying silent run
the two cheap checks in SKILL.md § Transcription pipeline (local
`infra/transcriptions/topology.yaml` / `sync_script` presence, and the
cross-instance `~/.bridge-capabilities/transcription.yaml` registry) — see
that section for the exact one-line note and the staleness wording.

**The destination is declared in the yaml, not guessed.**
`integrations.transcription.contexts` is a map of `<context> → { imports: <dir> }`
that says **where each context's transcripts must go**: a consumer instance
routes a customer context (e.g. `customer-x`) into its own imports; an operator
instance can route a context into another instance's imports. For **each**
context, resolve its
destination (`imports`, default `work.imports_dir`), expand `~` to an absolute
path, and pull just that one context into it:
```bash
# for each <ctx>: <dest> = integrations.transcription.contexts.<ctx>.imports
#                          (fallback: work.imports_dir)
BRIDGE_IMPORTS="<abs <dest>>" TRANSCRIBE_CONTEXTS="<ctx>" \
  "<integrations.transcription.sync_script>" pull
```
(Legacy list form `contexts: [a, b]` → all route into `work.imports_dir`.)

It lands transcripts as `<context>-<name>.md` (idempotent — the worker moves
each to `_debriefed/` so it's pulled once). The context prefix also drives
downstream routing (`<customer>-*` → customer repo per your rules; `<org>-*` → internal).
Skip silently if `enabled: false`; run the two-check surface above if the
block is absent; continue gracefully if the worker is unreachable (the script
exits non-zero — just proceed with whatever is already in imports) — none of
these three ever block the run. The reverse `push` direction (handing
un-transcribed audio found in the scan to the pipeline) is described in
SKILL.md § Transcription pipeline; the full worker contract lives in
`docs/transcription-worker.md`.

If no path argument, scan **all** of these sources (deduplicate by filename):

1. **Legacy imports dir** — `bridge-config.yaml` → `work.imports_dir`
   (path relative to repo root). If key missing, fall back to `work/imports/`.
2. **PARA recordings sources** — read `bridge-config.yaml` → `doc_sensor.scan_paths[*]`
   and include every entry where `kind: recordings` (or label contains "Audio").
   Resolve paths relative to `doc_sensor.onedrive_root` (the PARA tree root).
   This catches `2_AREAS/Import_Audio/` after the PARA migration.
3. **Optional fallback search** (only if above two yield nothing):
   `~/Desktop/`, `~/Downloads/`, and the Voice Memos store
   `~/Library/Group Containers/group.com.apple.VoiceMemos.shared/Recordings/` (macOS;
   unreadable from a launchd-started shell even with Full Disk Access, so this source
   only works from an interactive session). Another Bridge instance's
   `work/tasks/*/transcripts/` and `work/streams/*/transcripts/` are searched **only**
   when a workspace in `workflow/workspaces/` declares that instance as a member under
   `repos:`; an instance no workspace names is never read
   ([`rules/multi-instance-isolation.md`](../../../rules/multi-instance-isolation.md) Gate 1).

Match patterns: `*.mp3`, `*.m4a`, `*.wav`, `*.webm`, `*.txt`, `*.md`, `*.vtt`, `*.srt`.

For audio/text **pairs** (same basename, different extension): treat as one item
(e.g. `Voice Chat 20260331 1020.mp3` + `20260331 1020 Transcription.txt`).

**Skip already-processed files**: ignore anything in a `processed/` or
`_elsewhere/` subfolder of any source (`_elsewhere/` is the latch described
under "A find without a result" below). Cross-check filenames against `work/archive/days/{YYYY-MM}/` —
if `{DD}_{HHMM}_*.txt` already exists with matching basename, mark as
"already archived, original redundant" and offer cleanup instead of re-processing.

**Orphan-audio dedup is by CONTENT, not basename.** An audio found in imports
(or pushed back from the worker) is frequently a re-push of a recording that was
already debriefed — and the basename will NOT reveal it: bundle/transcript names
carry the **push date**, not the record date (and Audio Hijack stamps the
recording *start*, not the meeting time), so the same bytes show up under a
different name and slip past every name-based check above. Before re-transcribing
or re-debriefing **any** orphan audio, dedup by **md5 + byte-size** against the
PARA processed/ archive (`work.audio_archive_dir` under `doc_sensor.onedrive_root`
→ the `processed/` audio store):

1. For each orphan `.mp3`/`.m4a`, compute `md5` + `stat -f %z` and compare against
   the archived audios in `processed/`. **Never** trust the bundle/file date or
   the worker manifest `recorded_at` (both are push-time) — the audio's mtime + md5
   are the only truth.
2. **Match** (byte-identical) → already processed: trash the dupe, do **not** send
   it through the pipeline. Move the redundant worker bundle to `_debriefed/` and
   drop the redundant inbox bundle.
3. Also treat any transcript already under `~/Transcripts/<ctx>/_debriefed/` as
   done — never re-pull it. Only a true orphan (no md5 match **and** no
   `_debriefed/` entry) goes to the configured transcription worker (if any —
   see `docs/transcription-worker.md`; with no worker, list it for manual
   transcription instead).

This prevents a redundant re-transcript of a meeting that was already archived.

4. If import-rules enabled (`work.import_rules: true`):
   read `work/import-rules.yaml` for custom patterns
5. List found files in a preview table, confirm which to process

If path provided: use that file directly.

### A find without a result is not a find without a reason

A transcript sitting in the imports directory with nothing to show for it can
mean three very different things, and today they look identical on disk:

| Reality | How it looks in imports/ |
|---|---|
| not processed yet, belongs here | file with no result |
| belongs to another Bridge instance, already handled there | file with no result |
| deliberately left alone | file with no result |

`_debriefed/` is the only state store and it carries a single bit: processed by
**this** instance, yes or no. Everything else has no way to be expressed. This
bites hardest where recordings are routed by a single default context, which is
the normal configuration: every recording lands in one imports directory
regardless of which instance will actually work on it, and the transcript
frontmatter (`type`, `date`, `recorded_at`, `duration_min`, `language`,
`participants`, `source`) says nothing about ownership.

**Both readings are expensive.** Take the files at face value and you process
someone else's meeting, against `rules/multi-instance-isolation.md`. Ignore them
and you lose your own. Both fail silently, and both fail exactly when nobody is
watching.

So before reporting a transcript as unprocessed:

1. **Form a suspicion, do not answer.** Participants, the mandates named in the
   text, and `infra/instances/*.yaml` (each entry names its purpose, contexts
   and readers) give an indication. They do not give an answer.
2. **Ask the human once**, presenting the suspicion and its grounds.
3. **Keep the answer**, so the question is never asked twice:

   | Answer | Where the file goes |
   |---|---|
   | belongs here | normal run, then `_debriefed/` |
   | belongs to instance X | `_elsewhere/`, with `target: X` and the date |
   | leave it | `_elsewhere/`, with a reason and the date |

   `_elsewhere/` is a subfolder of the source the file was found in, beside
   `processed/` (for example `<imports_dir>/_elsewhere/`). The scan above skips
   it, which is what makes the answer stick.

**The latch matters as much as the question.** Without it every run asks again,
and a question asked every time is learned as noise and stops being answered.

> **The case behind this.** Asked whether anything had been missed,
> the flow counted the imports directory, found two transcripts from that
> evening with no result, and reported them as a gap, offering to process a
> twenty-minute three-party meeting. The user's answer was that both are handled
> in a different instance. The finding was a false alarm, and the false alarm is
> the point: nothing in the flow would have stopped the foreign content from
> being debriefed here. One sentence from the user did.

## Phase 1.5: Context Lookup (optional, capability-based)

`/debrief` declares the capabilities it needs:

| Phase 1.5 needs | Why |
|---|---|
| `calendar` | Authoritative attendees + event subject for Phase 2 / Phase 7 |
| `chat` | Action-item-flagged messages around meeting time for Phase 4 |
| `calls` | Optional — call participants when calendar event missing |

Discover providers in `bridge-config.yaml` →
`integrations.context_sources.*` where `enabled: true` AND `provides`
intersects the needed capability set. The provider's `skill:` field
names the installed skill that performs the pull. **No provider name
is hardcoded here** — same provider-fan-out pattern as Stream B
(trackers): a new provider is just a new config block, no workflow
code change.

**Window**: ±`debrief.context_window_min` minutes around the transcript
timestamp. Default: 30. Override per instance via top-level
`debrief.context_window_min:` in `bridge-config.yaml`.

**Window detection** (in priority order):

1. Filename timestamp pattern: `YYYYMMDD HHMM`, `YYYY-MM-DD HHMM`,
   `YYYY-MM-DD HH-MM-SS`, `{DD}_{HHMM}_*`
2. Audio/text file mtime (last-modified) when no pattern matches
3. Skip Phase 1.5 if neither resolves to a usable timestamp

**Per-capability fan-out** (in parallel, 10s timeout per provider):

| Capability | Pull behaviour | Extract |
|---|---|---|
| `calendar` | events overlapping the window via configured skill | event subject, organizer, required + optional attendees |
| `chat` | messages in `[t − window, t + window]` | participants, action-item-flagged messages, links |
| `calls` | call records in the same window | call participants, duration |

If multiple providers expose the same capability (e.g. both `outlook`
and `google` provide `calendar`), merge their results and deduplicate
by event id / message hash. If a provider's CLI/skill is missing or
unauthenticated → warning, skip that provider, continue. **Never abort
`/debrief` for a context-lookup failure.**

**Surface a compact preview before Checkpoint 1:**

```
Phase 1.5 context for {transcript-filename} @ {timestamp}:
  calendar: "{event subject}" — organizer: {name}, {N} attendees ({absent} absent)
  chat:     {N} call(s), {M} flagged messages in {window_min}min window
  [y] use as ground-truth  [s] skip context  [e] edit
```

**Phase 2 consumes this** as ground-truth anchors:
- Real attendees override Whisper-detected names → less reliance on
  `name-corrections.yaml` heuristics
- Calendar event subject seeds the slug + target-repo routing decision
- Calendar organizer becomes default `distribution_mandant` candidate
  for Phase 7

**Phase 4 consumes this** for the Context category (#6) — chat snippets
and call participant context that don't appear in the transcript itself.

**No matching providers** → skip Phase 1.5 silently and proceed to
Phase 2 with transcript-only inputs (legacy behaviour).

### Flags (batch modes)

| Flag | Behavior |
|------|----------|
| `--all` | Process **every** unprocessed transcript in imports/ in one run. After Phase 2 classification, present a single confirmation table for all files; user can deselect individuals before continuing. Useful for catching up after a few days/weeks. |
| `--date YYYY-MM-DD` | Process only transcripts whose filename starts with that date (matches `YYYYMMDD` or `YYYY-MM-DD` prefix patterns). |
| `--quick` | Switch to 5-phase quick-workflow (no task-reconciliation, no email, no formal protocol). |

`--all` and `--date` can combine with `--quick` for fast batch processing
of personal voice memos. They don't combine with `{path}` — when a path
is given, only that file is processed.

## Phase 2: Classify Meeting Type

Read `classification.md` for the full classification rules, workshop signals
regex, and participant detection logic.

Present **Checkpoint 1** (classification review) before proceeding.

### 2b. Series lookup (config-driven, no hardcoded names)

Before extraction, check whether this meeting belongs to a declared recurring
series. This is what turns "which of the four things do I trigger now?" into one
question with a proposed answer.

```bash
# Every declared series; `_`-prefixed files are the template and schema.
ls workflow/meetings/*.yaml 2>/dev/null | grep -v '/_'
```

For each, match the meeting's folder name against `folder_match` (regex, named
`date` group). On a hit, read `followup_skill`, `display_name` and `outputs.wiki`,
and carry the match through the run. Do not offer the hand-off here: it is
offered after Phase 5, see `SKILL.md` § Recurring series. The hit also tells you
the wiki target, so Phase 6 does not have to guess it.

**No match is the normal case**: continue silently. **Never** infer a series from
the folder name itself: `folder_pattern` is a display form and the real names
diverge (`-team-weekly` vs `-team-lead-weekly`, often with a free suffix).

## Phase 3: Apply Name Corrections

Read `classification.md` § Name Corrections for the correction categories and
`work/name-corrections.yaml` format. If `work/name-corrections.yaml` does not
exist, skip the file-based step (do not invent corrections).

**Resolve the context first.** Take the transcript's `<prefix>-` (`acme-2026-…`
→ `acme`) and map it to a workflow context: use
`integrations.transcription.contexts.<prefix>.context` if set, otherwise the
prefix itself (so `acme` → `workflow/contexts/acme.yaml`; a transcription context
named differently from its workflow context — e.g. `customer-x` → `customer-x-project` —
declares the link via that `context:` field, not by assuming equal names). Load
`workflow/contexts/<resolved>.yaml` if it exists and apply its `roster[].aliases`
+ `entities[].aliases` as corrections (e.g. a misheard surname mapped to its
canonical spelling, or a first-name variant normalised). These are the
per-context source of truth, kept in sync with the
transcriber's voice library, and take precedence over the cross-context
canonical list in `classification.md`. The resolved context's `entities[].task`
/ `.project` are carried into Phase 5 as reconciliation hints. If the context
defines no `meeting_protocol_routing` (e.g. an ADO-tracked client whose protocols
live in a work archive, not a wiki tree), Phase 6 falls back to generic
behaviour — do not force a wiki path.

## Phase 4: 7-Category Insight Extraction

Analyze the transcript and extract:

| Category | What to Extract |
|----------|----------------|
| **Facts** | Stated facts, numbers, dates, names |
| **Decisions** | What was decided, by whom, with what rationale |
| **Problems** | Issues raised, blockers, complaints |
| **Contradictions** | Conflicting statements or requirements |
| **Action Items** | Who does what by when — **explicit commitments AND hedged ones** (see below) |
| **Context** | Background information that explains decisions |
| **Open Questions** | Unresolved questions that need follow-up |

### Hedged action items — the most-missed category

Most real action items are **not** phrased as commitments. Searching only for
"X does Y by Z" reliably drops half the work of a session. Treat these as action
items too, and extract them with the same weight:

| Surface form | Example phrasing | Why it counts |
|---|---|---|
| Subjunctive / conditional | "we should probably re-check that", "one would have to challenge it" | a decision to revisit = work |
| Doubt about an existing solution | "maybe there is already a standard — we built this ourselves again" | an evaluation task |
| Delegation to a future agent | "some task could just look at what's still relevant in there" | a task, with the executor named |
| Preference without an owner | "those YAML files — I actually like them" | something must survive a rewrite = scope |
| Naming a thing to drop | "I'd just drop that package" | an action, not only a decision |
| Deferred judgement | "we'll only find that out once X is solved" | a **blocked** item — record it WITH its blocker |

**Cluster check before leaving Phase 4.** After extracting, ask once: *do several
of these items answer the same underlying question?* If yes, that cluster is a
work-stream in its own right and must be named as such — otherwise the individual
items look like loose ends and the stream stays invisible. A rewrite almost always
carries a second, quieter stream next to "introduce the new thing": **"what happens
to the old thing"** (what survives · what was needless in-house build · what gets
dropped · what becomes decidable only later).

### Daily Insights Aggregation (NEW)

Extracted insights are also **appended** to the day-aggregate file
`work/archive/days/{YYYY-MM}/{DD}_insights.md` (target-repo-aware — see
Phase 8). This file collects every meeting's insights for one day so
`/briefing` and `/archive` can show what happened that day at a glance.

Format (create if missing, append if exists):

```markdown
# Insights {Weekday} {DD.MM.YYYY}

**Transcriptions:**
- {HH:MM} — {meeting-type}: {slug-topic}

---

## {HH:MM} — {meeting-type-label}

### 1. FACTS
- ...
### 2. DECISIONS
- ...
### 3. PROBLEMS
- ...
### 4. CONTRADICTIONS
- ...
### 5. ACTION ITEMS
| Who | What | Deadline | Source |
|---|---|---|---|
| ... | ... | ... | this transcript |
### 6. CONTEXT
- ...
### 7. OPEN QUESTIONS
- ...

---
```

When multiple meetings on same day → append a new `## {HH:MM} — …` block;
do not rewrite existing blocks. The header `Transcriptions:` list grows too.

This is in addition to (not replacement of) Phase 6 protocol generation —
the protocol is the formal artifact for the wiki, the insights file is the
working log for the day.

## Phase 5: Task Reconciliation + Execute (Checkpoint 2)

Read `references/task-reconciliation.md` for the full flow. Summary:

1. Pre-load open issues from `reconcile_projects` (from classification config
   **and** the resolved context's `reconcile_projects`).
2. Score matches between action items and existing issues.
3. Build decision matrix (UPDATE/CREATE/REASSIGN/SKIP) with **minimum principle**:
   aim for 1–5 operations per meeting, group related micro-tasks into one
   comment on the parent issue rather than splitting.
4. Present **Checkpoint 2** — the matrix with WAS / WARUM / ASSIGNEE columns.
   **Every action item must appear as a matrix row, including the ones you propose
   NOT to track.** An item you decided to leave untracked belongs in the matrix as
   an explicit row (`SKIP — reason`), never as prose under the table. A remark below
   an approved table is not a question: the user approves the *matrix*, and anything
   outside it is silently lost.

   **Unbound action items force a question.** If action items have no tracker
   binding — no issue, no board item — Checkpoint 2 must ask outright whether to
   create them, as its own decision line:

   ```
   N action items have no issue. Create them?  [y] all  [n] none  [s N] selected
   ```

   **Inferring the answer from the transcript does not count.** "He said in the
   call he'd write the tasks himself" is context, not consent — people say that
   and still expect the agent to do it. Ask.
5. On `[y]`: execute approved operations (gh api + issue comments + assignees).
6. Return `updated_issues[]` and `new_issues[]` with URLs for later phases.

### 5a. Reconcile against EXISTING local tasks (not just GitHub issues)

GitHub-issue reconciliation alone misses local `work/tasks/*` tasks —
especially `bridge_only` ones (e.g. `example-project`) and any topic the
meeting only *mentions*. Do this in addition to the issue matrix:

1. **Entity hits (config):** for each `entities[]` from the resolved context
   whose name (or alias) appears in the transcript, the entity's `task:` names
   the existing local task it maps to.
2. **Discovery (no config):** scan `work/tasks/*/STATUS.md` + `work/streams/*/STATUS.md` + `work/board.md`
   for slug / stakeholder / keyword matches against the meeting's topics and
   action items — same matching as `rules/task-management-workflow.md`
   Active-task-check.
3. For each hit, add a matrix row whose op is **UPDATE-LOCAL** (append a dated
   note / cross-link to that task's STATUS.md) or **WIKI-XREF** (cross-reference
   in the related wiki area) — distinct from CREATE. A bare mention that is a
   *different* engagement than the task's focus → propose a clearly-labelled
   side-note, not a merge (let the user decide; never auto-merge unrelated work).
4. Surface these rows in the **same Checkpoint 2** matrix, so creating a new
   task, updating GitHub issues, and cross-linking existing local tasks are all
   one approval. **Do not** finish a debrief having created only a new task
   while silently ignoring the existing tasks the meeting touched.

Hard rule: this phase runs **before** Phase 6 protocol generation, so the
protocol can reference the real issue URLs.

### 5c. Stakeholder-channel check

If an action item is assigned to a stakeholder who, per a prior debrief finding or the
resolved context's roster, does not track `bridge_only` local tasks, ask whether a matching
GitHub issue should also be created or commented on. Search for an existing matching issue
first (assignee + keyword search across the relevant repos) before proposing a new one. A
`bridge_only` task is invisible to anyone outside this Bridge instance; if the point matters
to that stakeholder, it needs to land somewhere they actually look. Surface this as its own
line in Checkpoint 2, same as the unbound-action-items question above — don't infer that the
stakeholder will see it just because they said it themselves in the call.

### 5d. What becomes an inbox item

Debrief files into the Bridge inbox only what asks something of the **reader**. In a
measured instance, 26 of the 63 items debrief filed (41 %) were dropped unread: almost
every action item had been filed as `--kind decision|question --gate only-you`, often
`--urgency today`, with no date and no `closes_when`, and the briefing then listed all of
them under "Do every day". Apply these five rules before any `inbox.py add`:

1. **Only the reader's own actions.** Facts, context and knowledge from the meeting stay
   in the protocol and summary, never in the inbox (knowledge is not a decision). Other
   people's tasks stay in the protocol, and in their tracker where 5c or the workflow
   already says so. **Check the owner before every `add`:** the owner column of the
   protocol's action table, and the `next.who` of the task the item would name. When
   either names someone else, a finding about that step (a risk, a gap, "not discussed")
   is no item: write it into the task (`blocked_by`, or a note) where its owner reads it.
   Only a step the reader takes (ask the owner, sign, decide) becomes an item, worded
   as that step.
2. **Waiting is waiting.** "Wait for X's answer", "X will send", "X will do" asks nothing
   of the reader. File it and defer it at once with the date the meeting named, or a
   check-in a week out: `inbox.py defer <id> --until <YYYY-MM-DD> --on "<who>"` (add
   `--check` to have it ask how it stands on that day). Never file it as a question for
   the reader. Where the live source can tell, `add --waits-for-json '<probe>'` does the
   same without a date.
3. **Urgency follows the meeting.** `today` only when the meeting named today or
   tomorrow, otherwise `later`. A date named in the meeting becomes `--due`.
4. **A probe wherever the live source can tell.** A PR to merge, an issue to close, a file
   to appear: `--closes-when-json` with `gh_pr`, `gh_issue`, `path_exists` or
   `task_status` (see `docs/inbox.md` Probes), so the item closes itself and "closer:
   person" stays the exception.
5. **One item per action.** No inbox item for something a task's next step or a tracker
   issue (Phase 5) already carries. Use `--key` so a re-run files nothing twice.

## Phase 6: Generate Protocol

Read `protocol-templates.md` for the 4 depth-based templates (Full, Workshop,
Standard, Minimal) and their structure.

**Resolve the wiki path from the context, do not guess.** If the resolved
context (Phase 3) defines `meeting_protocol_routing`, the protocol path is
`<sync.defaults.wiki.root>/<meeting_protocol_routing[<classification>]>/<slug>.md`
— e.g. an internal strategy session → `<wiki>/protocols/strategy-meetings/`,
a team-weekly → `…/weekly-meetings/`, an ad-hoc one-on-one sync (`internal-sync`)
→ `…/protocols/` (top-level). Touch the routing map's `_index` MOC. Match the
frontmatter + section shape of the **existing neighbour protocols** in that
folder. Only fall back to the generic `wiki_path` from `classification.md`
when the context defines no routing map. The wiki target repo for an internal
context is the one declared in the context's `sync.defaults.wiki.repo`
(org-internal data → org wiki) — never hardcoded here.

Embed the **real URLs** from Phase 5 in the protocol (related_issues
frontmatter + inline references in Action Items table). If protocol is
written before Phase 5 updates land, links will be broken.

**Org topics are wiki-obligated (`work.meetings.tracked_obligations.wiki_protocol`).**
When the resolved context's `scope == org` (per `required_for_scopes`), this meeting
**owes a wiki protocol** — the *relevant parts* (decisions, action items, the key
discussion topics — NOT the full transcript), written to the context's wiki
(`sync.defaults.wiki.repo` + `meeting_protocol_routing`). Two hard rules:

- **Source-pointer:** every org protocol carries a `source:`
  line pointing back to the **archived original** (audio + naked transcript paths from
  `work.meetings.raw_record_dir`) **and** the `summary.md` — so a reader can trace
  any claim to the recording. Never embed the full transcript in the wiki.
- **Track + don't force:** writing to the shared wiki is **gated** (`write_is_gated`)
  — a deliberate push, never an auto-flood. If you write it now, set the summary.md
  frontmatter `wiki: { status: done, repo: …, path: … }`. If there's **no time**
  (capture-only debrief) **and a protocol is actually owed**, set `wiki: { status: pending }`; a meeting that owes none (internal 1:1 sync, no series) stays `n/a`, because a `pending` nobody closes only trains the briefing to be ignored. The **/briefing** then
  surfaces it as a missing org protocol (workflow Stream A 5b) so it is never lost.
  Same model for tasks: extracted now (Phase 5) → `tasks: { status: done }`, deferred
  → `tasks: { status: pending }` + a `triage.md`, which /briefing also surfaces.
  **Closing is part of the debrief, not a later chore.** A triage.md is closed by
  `status: triaged`, the one value written (`done` and `decided` are older spellings,
  still read, never written). Write it at creation when the file holds no open point,
  and the moment the last open point is ticked, whoever ticks it. An open point is a
  `- [ ]` row (or `☐`), or a table row whose status cell reads `offen`. Nothing else
  is open: a list of omissions or plain notes is closed from birth. A file left
  `pending-triage` with every row ticked is the dead weight that taught the briefing
  to be ignored.

This is the answer to "debrief = capture, briefing = remind": a debrief MAY go deep
(Phase 5 tasks + Phase 6 protocol) or stay shallow (capture + set both statuses
`pending`); either way the obligations are tracked in the summary frontmatter and
the briefing is the safety-net.

### Gold-Standard Meeting Protocol Output

For customer calls (and internal follow-ups), build a per-meeting home with
transcripts co-located, run the anchoring tool, then write `summary.md` from
the template — every claim carries a one-click evidence link.

**1. Build the meeting home and co-locate transcripts.**

```
work/tasks/_meetings/<YYYY-MM-DD>-<slug>/
  transcript-call.md        ← customer call (copied here, not just an archive pointer)
  transcript-internal.md    ← internal follow-up, if one exists (optional)
  summary.md                ← produced in steps below
```

`work.meetings.home_dir` in `bridge-config.yaml` may override the `work/tasks/_meetings/`
prefix. The originals (audio + naked transcript) stay in the external archive (`record:`
frontmatter points there); the co-located copies here are what the summary links into —
a deliberate exception to the Phase 8 pointer-only rule, scoped to gold-protocol meetings.

**2. Anchor the transcripts.**

```bash
python skills/meeting-transcription/scripts/anchor_transcript.py \
  <home>/transcript-call.md <home>/transcript-internal.md --prefix c i
```

This is a **mechanical transform owned by the `meeting-transcription` skill** (the
transcript producer), invoked bridge-side here — it rewrites each utterance in-place
with a stable anchor `<a name="c-NNN"></a>` and a relative timestamp `[+MM:SS]`,
and writes `transcript-call.index.tsv` / `transcript-internal.index.tsv`
(columns: `anchor ⇥ rel ⇥ speaker ⇥ text`). Idempotent. The worker merge stays
untouched. Interpretation always happens in-session (hard rule).

**3. Write `summary.md` from `work/templates/meeting-gold-summary.md`.**

Fixed section order — never reorder:

```
## Contents           (TOC → anchor links to the five sections below)
## Short Summary      (3–5 sentences; load-bearing statements already linked)
## Detailed Summary   (prose, every claim linked)
## Facts              (table: # | Fact/Decision | Evidence)
## Recommended Tasks  (table: # | Task | Owner | Evidence | Issue/Task)
## Sources
```

**Evidence-link convention — every claim, no exceptions:**

```markdown
[↪ Speaker +mm:ss](transcript-call.md#c-NNN)
```

Resolve `c-NNN` from the `.index.tsv` sidecar: grep the statement keyword →
read the `anchor` column of the matching row. Use `i-NNN` for claims from
`transcript-internal.md`. Never leave a claim unlinked.

**Issue/Task column:** leave `—` when the row is first written; fill with the
GitHub issue URL once the task is created via `github-projects-manager` (Phase 5
runs before this step for exactly that reason — real URLs are available here).

**The reference column is mandatory in every task/action-item table you write —
protocol, wiki page and summary alike.** When no issue exists it carries an
explicit, self-explaining value, never nothing and never a bare slug:

| Situation | Value |
|---|---|
| Issue exists | the linked issue reference |
| No issue yet | local task link + `— (no issue yet)` |
| Deliberately no issue | `— (decision)` / `— (blocked until X)` — say which |

Dropping the column when there happen to be no issues is the failure mode this
rule exists for: it makes "not tracked" indistinguishable from "not noticed".

**Propagate links to EVERY artifact, not just the one you looked at last.** When
issues are created after the protocol was written, the same references must land
in *all* documents this debrief produced — gold summary, wiki protocol, the daily
insights file, the person/topic stream files, and each cross-linked task. Walk the
list explicitly; a link that exists in one artifact and not the others reads as
"nothing was created" to whoever opens the other one.

**Worked example shape:** a meeting home like
`work/tasks/_meetings/<date>-<slug>/` containing `summary.md` plus the
co-located anchored transcripts.

Optionally mirror the gold summary into your knowledge repo if your context
defines one (then set the summary's `wiki:` frontmatter to `done` + url).

## Phase 7: Distribution Email (optional)

Read `references/distribution-email.md` for the full flow.

**Auto-draft** (unchanged) — the full recipient-resolution + draft flow below runs
automatically when:
- `meeting_types.{type}.distribution.email: true` in classification config, OR
- user flag `--email`

**Always-offer** (learned 2026-08-12) — even when auto-draft doesn't trigger, ask once at
the end of the debrief: *"Kurze Zusammenfassung als Mail-Entwurf vorbereiten? [y/N]"*. On
yes, run the same draft flow but ask for the recipient explicitly rather than
auto-resolving it; never guess a recipient for confidential/internal topics. Meeting
participants often want a follow-up summary they didn't think to request explicitly.

Summary:
1. Resolve recipients from `identity/mandants/{distribution_mandant}.yaml` — only
   **participants**, never absent team members.
2. Build compact body (< 60 lines) with live issue URLs from Phase 5.
3. Write drafts at `work/drafts/emails/{date}-{slug}.{md,txt}`.
4. **Checkpoint 3:** `[s]` send via your mail skill (org overlay, optional) · `[o]` open Apple Mail draft
   · `[k]` keep as draft · `[e]` edit first. Default recommendation: `[o]`
   (human-in-the-loop for visible-to-others actions).

## Phase 8: Update Task Management + Archive

> **Layout-SoT:** every path in this phase comes from `work.meetings.*` in
> `bridge-config.yaml` (the central meeting-layout prescription). Do not hardcode —
> read `raw_record_dir`, `home_dir`, `summary_file`, `triage_file`, `insights_dir`,
> `summary_format`. This keeps the worker, /debrief and /briefing on one structure.

1. Add log entry to `work/log.md`. Pick the type emoji from
   `bridge-config.yaml → activity_types` (fallback `📝` if not configured):
   ```
   | {YYYY-MM-DD HH:MM} | {emoji} | {context} | /debrief: {filename} — {n} updates, {n} creates, email {s|o|k} |
   ```
2. For any action item that became neither an issue nor a calendar entry,
   add a TODO line to log.md under the current day-block.
2b. **PROCESSING-LOG.md (OneDrive)** — if `${onedrive_root}/PROCESSING-LOG.md`
   exists, append an audit-trail line with full source filename, full target path,
   and a one-line summary. Cross-system trail for documents that originated from
   the OneDrive doc-system pipeline.
3. Determine **target repo** from the routing decision in Phase 2 (see
   `classification.md` § Target-Repo Routing). Default = current repo's
   `work/archive/days/{YYYY-MM}/`. Customer-specific transcripts route to the
   resolved context's `target_instance` (e.g. a customer-x-context meeting → that
   instance) and lead interviews (`wiki/leads/{slug}/meetings/`) override the
   default.
4. Propose archiving. **The worker delivers a NAKED transcript
   (no `claude -p` summary) and the summary is produced HERE in-session,
   context-aware** (name-conventions, ecosystem, board, open issues, contexts,
   prior meetings). The three artifacts go to three homes:
   - **Naked transcript + audio → PARA, PAIRED, OUTSIDE the repo** (the immutable,
     reusable meeting record = the recoverable "original"; in the backup, repo
     stays lean). Path = `work.meetings.raw_record_dir` (relative to
     `doc_sensor.onedrive_root` = PARA root; expand it). **Same stem for both**
     (`work.meetings.transcript_pairing: paired`): `{YYYY-MM-DD}_{HHMM}_{slug}.mp3`
     (audio) + `…{slug}.md` (naked transcript, frontmatter `type:
     work.meetings.transcript_type`). **Always RENAME descriptively** — never the
     raw source name (`Voice Chat 20260603 1506.mp3`). `processed/` is scanner-skipped.
     Whether the **audio** is archived at all is decided by `audio_retention`
     (step 4b); the naked transcript is archived either way.
   - **Context-aware summary → `{home_dir}/{YYYY-MM-DD}-{slug}/{summary_file}`**
     (`work.meetings.home_dir` + `summary_file`, i.e. `…/summary.md`), in the
     **`themen-toc` format** (`work.meetings.summary_format`): a topic
     table-of-contents (topics + time ranges) at the very top, then TL;DR ·
     decisions · action items · topics in detail · open questions. Frontmatter
     `record:` points to the PARA audio + transcript (pointer-only — the transcript
     is NOT copied into the repo). Mark it *"do not share 1:1 — regenerable"*;
     sharing is a deliberate, audience-filtered step. **Never fuse
     summary+transcript into one repo file** (old behaviour).
   - **Tasks → triage**: `{home_dir}/{YYYY-MM-DD}-{slug}/{triage_file}`
     (`work.meetings.triage_file`, i.e. `…/triage.md`), action items as `- [ ]` rows,
     `status: pending-triage` only if at least one row is open, otherwise
     `status: triaged` straight away. A debrief CAPTURES; the **/briefing** surfaces
     the open points and is where you DECIDE them. Do not force task decisions here.
     Every decided point becomes `- [x]`; the last one flips the file to `triaged`.
   **Never trash the source audio on your own judgement**: MOVE the mp3/m4a into
   the PARA archive, even when the worker holds a copy. The one thing that may
   remove a recording is an explicit `audio_retention` policy (step 4b), and
   only after its transcript is verified. The naked transcript
   often survives only on the worker bundle (`transcript-raw.md`) — `scp` it into
   PARA alongside the audio. The `~/.Trash/` route is for worthless voice memos
   only (<60s, no speaker change), never for meetings. Use Python + collision-check
   for bulk moves (zsh-regex trap), never overwrite an existing target.
4b. **Audio retention: `work.meetings.audio_retention`.** A recording is raw
   material for a transcript; some instances keep it, some do not. Read the block
   and obey it. **Absent block = `policy: keep`**, i.e. today's behaviour: archive
   the audio next to the transcript and change nothing else. Never infer the
   policy from what a neighbouring file happens to look like; read the key.

   | Key | Meaning |
   |---|---|
   | `policy: keep` | Audio stays everywhere. Default when the block is absent. |
   | `policy: drop_after_transcript` | Once the transcript is written and verified, the audio is removed. |
   | `require_transcript: true` | **Hard stop.** Never remove a recording that has no transcript, it would be gone without trace. Verify the transcript exists and is non-empty *at its target path* first. |
   | `drop_from: [imports, archive, worker]` | Where to remove it: the import dir (incl. the processed-marker dir), the PARA archive, and the transcription worker's bundle. |
   | `method: trash` | Always the machine's own trash, local and remote, never `rm`. A wrong call stays recoverable until the trash is emptied. |

   Three rules that make this safe, each one paid for once:

   - **Prove before you delete.** Compare the copies by **hash**, not by size or
     by filename, and only then remove. Two recordings of the same meeting can
     share a byte count and still differ.
   - **The worker keeps its evidence.** Remove only `meeting.mp3` from a bundle.
     `manifest.yaml` and the raw transcript stay: the pre-push duplicate check
     reads the manifests (`recorded_at` + `duration_s`), and deleting them makes
     the same recording transcribable twice, silently.
   - **A skipped file is a finding, not a footnote.** Report every recording the
     policy could not remove (no transcript, hash mismatch, trash refused) with
     its reason. Silence here reads as success.

5. Update the **daily insights file** at `{target_repo}/{work.meetings.insights_dir}/{YYYY-MM}/{DD}_insights.md`
   (append the per-meeting insights block from Phase 4) — small, in-repo, what
   `/briefing` + `/archive` parse. Its `source:` line points at the archived naked
   transcript + the `summary.md` (NOT a repo-local transcript copy). (The bulky
   naked transcript itself lives in PARA, not here.)
6. Never move without `[a]` confirmation — user may want to re-run the flow.

### Bulk-Move Safety Rules

When moving multiple files in this phase:
- **Use Python**, not zsh-Regex. The Bash tool runs zsh; `BASH_REMATCH` is
  always empty there → captures collapse, all targets become `_.txt` →
  silent overwrite chain → data loss.
- **Dry-run with collision detector first**: build the full target list,
  check `target.exists()` for each, show user a confirmation table, only
  then execute.
- **`mv -n` (no-clobber)** for shell calls; `pathlib.rename` raises on
  existing target by default — both safer than plain `mv`.
- **OneDrive-synced source folders**: `mv` out of OneDrive does NOT
  reliably create a recycle-bin entry on macOS Tahoe + FileProvider.
  Before bulk-moving from OneDrive, copy locally first or accept that
  recovery requires the SharePoint Stage-2 admin recycle bin.

## Example output sketch (team-weekly, 8 phases with checkpoints)

```
→ transcript: {imports_dir}/20260101 0900 Transcription.txt
✓ Phase 2 classification: team-weekly, 4 participants (charlie absent)
  [y] continue  [e] edit  [c] cancel  > y
✓ Phase 3 name-corrections applied: Sammy→Sam, Rob→Robin
✓ Phase 4 extraction: 12 facts · 4 decisions · 8 actions · 2 open questions
  Phase 5 reconciliation (Project #7):
    # | Op     | Target | Action item                | Ass.     | Reason
    1 | UPDATE | #42    | Example issue A            | alice    | HI match, status change
    2 | UPDATE | #41    | Example issue B            | alice    | HI match, dep on #42
    3 | UPDATE | #38    | Example issue C (3 combined)| bob     | MED match, via comment
  [y] alle / [e N] edit / [s N] skip  > y
✓ Phase 5 executed: 3 updates applied (2 field changes, 3 comments)
✓ Phase 6 protocol written: wiki/{org}/protocols/weekly-meetings/{YYYY-MM-DD}-weekly.md
✓ Phase 7 email draft: work/drafts/emails/{YYYY-MM-DD}-weekly-summary.md
  [s] send / [o] Apple Mail draft / [k] keep / [e] edit  > o
✓ Phase 7 Apple Mail draft opened (4 recipients, charlie excluded)
✓ Phase 8 log.md updated · audio+naked transcript → PARA (paired) · summary.md (themen-toc) + triage.md → _meetings/{YYYY-MM-DD}-weekly/ · insights → days/{YYYY-MM}/{DD}_insights.md
```

## Import Rules (optional)

If `work.import_rules: true` in bridge-config.yaml, read `work/import-rules.yaml`:

```yaml
rules:
  - pattern: "weekly-*.m4a"
    action: debrief
    context: internal
    auto_tasks: true

  - pattern: "client-*.txt"
    action: debrief
    context: customer
    auto_tasks: true

  - pattern: "*.pdf"
    action: file
    destination: docs/
```

## Integration

- **process-transcription** (global skill, if installed): Handles org-specific
  participant lists, wiki directory routing, and customer-specific templates.
  When present, debrief defers meeting classification and protocol routing to it.
- **github-projects-manager**: Provides governance rules and execution
  patterns for GitHub issue creation from extracted tasks.
- **Project Registry** (`workflow/projects/*.yaml`): Source of truth for field values
  when creating GitHub issues from meeting action items.
